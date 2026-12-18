"""Проверки связей, суммирования тиражей и переноса поставок при закрытии."""
from django.db import IntegrityError, transaction
from rest_framework.test import APITestCase

from press import tests as project_tests
from press.models import Distribution, Editor, Shipment


class Variant6Audit(APITestCase):
    setUp = project_tests.PressServiceAPITests.setUp

    def test_editor_link_is_optional_and_unique(self):
        self.assertFalse(Editor.objects.filter(user=self.po_user).exists())
        self.assertIsNone(self.ed2.user_id)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Editor.objects.create(last_name="Test", first_name="Test", user=self.ed_user)
        self.ed_user.delete()
        self.ed1.refresh_from_db()
        self.assertIsNone(self.ed1.user_id)

    def test_threshold_counts_both_printing_houses(self):
        self.client.force_authenticate(self.vw_user)

        def totals(limit):
            response = self.client.get("/api/queries/small-deliveries/", {"less_than": limit})
            self.assertEqual(response.status_code, 200)
            return [row["total_quantity"] for row in response.data
                    if row["newspaper_id"] == self.np1.pk and row["post_office_id"] == self.po1.pk]

        self.assertEqual(totals(400), [])
        self.assertEqual(totals(401), [400])

    def _issue(self):
        self.client.force_authenticate(self.op_user)
        response = self.client.post("/api/issues/", {
            "newspaper": self.np1.pk, "release_date": "2026-12-05"
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.rows = Shipment.objects.filter(issue_id=response.data["id"], post_office=self.po1)
        self.assertEqual(sorted(self.rows.values_list("quantity", flat=True)), [100, 300])

    def _snapshot(self):
        self.ph1.refresh_from_db()
        return (self.ph1.status, self.ph1.closed_at,
                list(Distribution.objects.order_by("pk").values()),
                list(Shipment.objects.order_by("pk").values()))

    def _close(self, when):
        before = self._snapshot()
        response = self.client.post(f"/api/printing-houses/{self.ph1.pk}/close/",
                                    {"closed_at": when}, format="json")
        self.assertIn(response.status_code, (200, 409), response.data)
        if response.status_code == 409:
            self.assertEqual(self._snapshot(), before, "Rejection must roll back the entire operation")
        return response.status_code

    def test_earlier_open_order_must_move_or_block_closure(self):
        self._issue()
        if self._close("2026-12-06") == 200:
            self.assertFalse(self.rows.filter(printing_house=self.ph1, status="planned").exists(),
                             "300 pending copies were left at a closed printing house")
            self.assertEqual(sum(self.rows.filter(status="planned").values_list("quantity", flat=True)), 400)

    def _preserve_history(self, actions):
        self._issue()
        target = self.rows.get(printing_house=self.ph2)
        for action in actions:
            result = self.client.post(f"/api/shipments/{target.pk}/{action}/", {}, format="json")
            self.assertEqual(result.status_code, 200, result.data)
        history = self.rows.values().get(pk=target.pk)
        self._close("2026-12-05")
        target.refresh_from_db()
        self.assertEqual(target.quantity, 100, "A historical row absorbed 300 unshipped copies")
        self.assertEqual(self.rows.values().get(pk=target.pk), history)
        self.assertEqual(sum(self.rows.filter(status="planned").values_list("quantity", flat=True)), 300)

    def test_never_merge_pending_into_shipped(self):
        self._preserve_history(["ship"])

    def test_never_merge_pending_into_received(self):
        self._preserve_history(["ship", "receive"])

    def test_protected_deletes_return_409_not_500(self):
        self.client.force_authenticate(self.op_user)
        self.assertEqual(self.client.delete(f"/api/editors/{self.ed1.pk}/").status_code, 409)
        self.assertEqual(self.client.delete(f"/api/printing-houses/{self.ph1.pk}/").status_code, 409)
        self.assertEqual(self.client.delete(f"/api/post-offices/{self.po1.pk}/").status_code, 409)

    def test_queries_handle_unicode_digits_and_huge_numbers_safely(self):
        self.client.force_authenticate(self.vw_user)
        for bad in ("²", "9" * 25, "001"):
            r2 = self.client.get("/api/queries/top-editor/", {"printing_house": bad})
            self.assertIn(r2.status_code, (400, 404))
            r5 = self.client.get("/api/queries/destinations/", {"newspaper": bad, "address": "Правды"})
            self.assertEqual(r5.status_code, 200)

    def test_superuser_receives_operator_role_and_printing_sees_all_routes(self):
        from press.models import User
        admin = User.objects.create_superuser(username="root_admin", email="r@test.local", password="pw")
        self.client.force_authenticate(admin)
        me = self.client.get("/auth/users/me/")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.data["role"], "operator")

        self.client.force_authenticate(self.pr_user)
        dist = self.client.get("/api/distribution/")
        self.assertEqual(dist.status_code, 200)
        self.assertEqual(len(dist.data), 3)
