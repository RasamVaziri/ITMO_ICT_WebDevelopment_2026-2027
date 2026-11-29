from datetime import date
from decimal import Decimal
from django.db.models import Sum
from rest_framework import status
from rest_framework.test import APITestCase
from press.models import (
    Distribution, Editor, IndexChange, Issue,
    Newspaper, PostOffice, PrintingHouse, Shipment, User,
)


class PressServiceAPITests(APITestCase):
    def setUp(self):
        self.ph1 = PrintingHouse.objects.create(name="Типография №1", address="ул. Правды, 10")
        self.ph2 = PrintingHouse.objects.create(name="Типография №2", address="пр. Обуховской Обороны, 45")
        self.po1 = PostOffice.objects.create(number=190001, address="Невский пр., 10")
        self.po2 = PostOffice.objects.create(number=190002, address="Садовая ул., 22")

        self.op_user = User.objects.create_user(username="op", password="pw", role=User.Role.OPERATOR)
        self.ed_user = User.objects.create_user(username="ed", password="pw", role=User.Role.EDITOR)
        self.pr_user = User.objects.create_user(
            username="pr", password="pw", role=User.Role.PRINTING, printing_house=self.ph1
        )
        self.po_user = User.objects.create_user(
            username="po", password="pw", role=User.Role.POSTAL, post_office=self.po1
        )
        self.vw_user = User.objects.create_user(username="vw", password="pw", role=User.Role.VIEWER)

        self.ed1 = Editor.objects.create(last_name="Соколов", first_name="Алексей", user=self.ed_user)
        self.ed2 = Editor.objects.create(last_name="Громова", first_name="Ольга")

        self.np1 = Newspaper.objects.create(
            title="Утренний курьер", index="И100", price=Decimal("50.00"), periodicity="daily", editor=self.ed1
        )
        self.np2 = Newspaper.objects.create(
            title="Вечерний обзор", index="И200", price=Decimal("130.00"), periodicity="weekly", editor=self.ed2
        )

        Distribution.objects.create(newspaper=self.np1, printing_house=self.ph1, post_office=self.po1, quantity=300)
        Distribution.objects.create(newspaper=self.np1, printing_house=self.ph2, post_office=self.po1, quantity=100)
        Distribution.objects.create(newspaper=self.np2, printing_house=self.ph1, post_office=self.po2, quantity=600)

    def test_djoser_registration_and_token_login(self):
        r = self.client.post("/auth/users/", {"username": "newuser", "password": "StrongPassword123!"})
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        r_login = self.client.post("/auth/token/login/", {"username": "newuser", "password": "StrongPassword123!"})
        self.assertEqual(r_login.status_code, status.HTTP_200_OK)
        token = r_login.data["auth_token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        me = self.client.get("/auth/users/me/")
        self.assertEqual(me.data["role"], "viewer")

    def test_issue_creation_snapshots_price_and_creates_shipments_and_index_change(self):
        self.client.force_authenticate(self.ed_user)
        res = self.client.post("/api/issues/", {"newspaper": self.np1.id, "release_date": "2026-12-01"})
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        issue_id = res.data["id"]
        self.assertEqual(Shipment.objects.filter(issue_id=issue_id, status="planned").count(), 2)

        # Редактор меняет цену и индекс своей газеты — цена вышедшего выпуска не меняется, а смена индекса логируется
        patch_res = self.client.patch(
            f"/api/newspapers/{self.np1.id}/", {"price": "75.00", "index": "И105"}, format="json"
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        self.assertEqual(Issue.objects.get(pk=issue_id).price, Decimal("50.00"))
        self.assertEqual(IndexChange.objects.filter(newspaper=self.np1, old_index="И100", new_index="И105").count(), 1)

        info_res = self.client.get(f"/api/newspapers/{self.np1.id}/info/")
        self.assertEqual(info_res.status_code, status.HTTP_200_OK)
        self.assertEqual(info_res.data["index"], "И105")
        self.assertEqual(len(info_res.data["index_history"]), 1)

    def test_ship_and_receive_by_staff_and_periodic_report(self):
        self.client.force_authenticate(self.op_user)
        res = self.client.post("/api/issues/", {"newspaper": self.np1.id, "release_date": "2026-11-28"})
        sh = Shipment.objects.get(issue_id=res.data["id"], printing_house=self.ph1, post_office=self.po1)

        # Сотрудник типографии №1 отмечает отгрузку
        self.client.force_authenticate(self.pr_user)
        r_ship = self.client.post(f"/api/shipments/{sh.id}/ship/")
        self.assertEqual(r_ship.status_code, status.HTTP_200_OK)
        self.assertEqual(r_ship.data["status"], "shipped")

        # Сотрудник почтового отделения №1 подтверждает получение
        self.client.force_authenticate(self.po_user)
        r_rec = self.client.post(f"/api/shipments/{sh.id}/receive/")
        self.assertEqual(r_rec.status_code, status.HTTP_200_OK)
        self.assertEqual(r_rec.data["status"], "received")

        # Отчёт за период
        self.client.force_authenticate(self.vw_user)
        rep = self.client.get("/api/reports/printing-houses/?date_from=2026-11-01&date_to=2026-11-30")
        self.assertEqual(rep.status_code, status.HTTP_200_OK)
        self.assertEqual(rep.data["city_totals"]["total_copies"], 400)

    def test_all_five_analytical_queries(self):
        self.client.force_authenticate(self.vw_user)
        q1 = self.client.get("/api/queries/printing-addresses/?title=Утренний")
        self.assertEqual(len(q1.data), 2)

        q2 = self.client.get(f"/api/queries/top-editor/?printing_house={self.ph1.id}")
        self.assertEqual(q2.data["editor_last_name"], "Громова")
        self.assertEqual(q2.data["circulation"], 600)

        q3 = self.client.get("/api/queries/post-offices-by-price/?price_gt=100")
        self.assertEqual(len(q3.data), 1)
        self.assertEqual(q3.data[0]["post_office__number"], 190002)

        q4 = self.client.get("/api/queries/small-deliveries/?less_than=500")
        self.assertEqual(len(q4.data), 1)
        self.assertEqual(q4.data[0]["total_quantity"], 400)

        q5 = self.client.get("/api/queries/destinations/?newspaper=Утренний&address=Правды")
        self.assertEqual(len(q5.data), 1)
        self.assertEqual(q5.data[0]["post_office__number"], 190001)

    def test_close_printing_house_preserves_post_office_demands_and_409_when_last(self):
        self.client.force_authenticate(self.op_user)
        self.client.post("/api/issues/", {"newspaper": self.np1.id, "release_date": "2026-12-05"})

        before = {
            (r["newspaper_id"], r["post_office_id"]): r["s"]
            for r in Distribution.objects.values("newspaper_id", "post_office_id").annotate(s=Sum("quantity"))
        }

        r_close = self.client.post(
            f"/api/printing-houses/{self.ph1.id}/close/", {"closed_at": "2026-12-01"}, format="json"
        )
        self.assertEqual(r_close.status_code, status.HTTP_200_OK)

        after = {
            (r["newspaper_id"], r["post_office_id"]): r["s"]
            for r in Distribution.objects.values("newspaper_id", "post_office_id").annotate(s=Sum("quantity"))
        }
        self.assertEqual(before, after)

        # Попытка закрыть последнюю оставшуюся типографию должна вернуть 409 Conflict
        r_last = self.client.post(
            f"/api/printing-houses/{self.ph2.id}/close/", {"closed_at": "2026-12-02"}, format="json"
        )
        self.assertEqual(r_last.status_code, status.HTTP_409_CONFLICT)
