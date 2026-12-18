from rest_framework.test import APITestCase
from press import tests as fixtures
from press.models import PrintingHouse, Distribution, Shipment, User


class Workflows(APITestCase):
    setUp = fixtures.PressServiceAPITests.setUp

    def issue(self, paper):
        self.client.force_authenticate(self.op_user)
        res = self.client.post('/api/issues/', {'newspaper': paper.pk, 'release_date': '2026-12-05'})
        self.assertEqual(res.status_code, 201, res.data)
        return res.data['id']

    def test_automatic_fallback_and_explicit_conflict(self):
        third = PrintingHouse.objects.create(name='Запасная', address='Новый пр., 1')
        number = self.issue(self.np1)
        dest = Shipment.objects.get(issue_id=number, printing_house=self.ph2)
        self.assertEqual(self.client.post(f'/api/shipments/{dest.id}/ship/').status_code, 200)
        url = f'/api/printing-houses/{self.ph1.id}/close/'
        before = list(Distribution.objects.order_by('id').values())
        explicit = self.client.post(url, {'targets': {str(self.np1.pk): self.ph2.pk}}, format='json')
        self.assertEqual(explicit.status_code, 409)
        self.assertEqual(list(Distribution.objects.order_by('id').values()), before)
        auto = self.client.post(url, {}, format='json')
        self.assertEqual(auto.status_code, 200, auto.data)
        self.assertEqual(Shipment.objects.get(issue_id=number, printing_house=third).quantity, 300)
        dest.refresh_from_db()
        self.assertEqual((dest.status, dest.quantity), ('shipped', 100))

    def test_no_unassigned_or_reader_ledger(self):
        self.issue(self.np1)
        for user in [self.vw_user, self.ed_user, User.objects.create(username='unassigned', role='postal')]:
            self.client.force_authenticate(user)
            self.assertEqual(self.client.get('/api/shipments/').status_code, 403)
        self.client.force_authenticate(self.pr_user)
        rows = self.client.get('/api/shipments/').data
        self.assertEqual([r['printing_house'] for r in rows], [self.ph1.id])
        self.client.force_authenticate(self.op_user)
        self.assertEqual(self.client.patch(f"/api/shipments/{rows[0]['id']}/", {'status': 'received'}).status_code, 405)

    def test_breakdown_and_empty_houses(self):
        PrintingHouse.objects.create(name='Без заказов', address='Точка 3')
        self.np2.title = self.np1.title
        self.np2.save()
        issue = self.issue(self.np1)
        self.issue(self.np2)
        self.issue(self.np1)
        row = Shipment.objects.get(issue_id=issue, printing_house=self.ph1)
        for event in ['ship', 'receive']:
            self.assertEqual(self.client.post(f'/api/shipments/{row.id}/{event}/').status_code, 200)
        url = '/api/reports/printing-houses/'
        data = self.client.get(url).data
        self.assertEqual(len(data['printing_houses']), 3)
        city = data['city_totals']
        self.assertEqual((city['total_copies'],city['planned'],city['shipped'],city['received'],city['dispatched']),
                         (1400,1100,0,300,300))
        house = next(h for h in data['printing_houses'] if h['printing_house_id'] == self.ph1.id)
        self.assertEqual(len(house['by_newspaper']), 2)
        self.assertEqual(sum(r['copies'] for r in house['by_post_office']), 1200)
        self.assertEqual(len(self.client.get(f'/api/newspapers/{self.np1.id}/info/').data['issues']), 2)
        zeros = self.client.get(url, {'date_from':'2026-12-06'}).data['printing_houses']
        self.assertEqual([h['total_copies'] for h in zeros], [0, 0, 0])
        self.assertEqual(self.client.get(url, {'date_from':'2026-02-30'}).status_code, 400)
        self.assertEqual(self.client.get(url, {'date_from':'2026-01-02', 'date_to':'2026-01-01'}).status_code, 400)

    def test_editor_and_protected_delete(self):
        self.issue(self.np1)
        self.assertEqual(self.client.delete(f'/api/newspapers/{self.np1.pk}/').status_code, 409)
        url = f'/api/editors/{self.ed2.id}/'
        self.assertEqual(self.client.patch(url,{'user': self.po_user.id}).status_code,400)
        self.assertEqual(self.client.get('/api/editors/accounts/').status_code,200)
        self.client.force_authenticate(self.ed_user)
        self.assertEqual(self.client.get('/api/editors/accounts/').status_code,403)
        self.assertEqual(self.client.patch(f'/api/newspapers/{self.np2.pk}/',{'price': 40}).status_code,403)
        self.assertEqual(self.client.patch(f'/api/newspapers/{self.np1.pk}/',{'title':'test'}).status_code,400)
        self.assertEqual(self.client.get(f'/api/newspapers/{self.np1.pk}/').data['editor_user_id'],self.ed_user.id)

    def test_profile_and_credentials(self):
        self.client.force_authenticate(self.vw_user)
        res = self.client.patch('/auth/users/me/', {'phone':'777', 'role':'operator', 'username':'forbidden'})
        self.assertEqual(res.status_code,200,res.data)
        self.vw_user.refresh_from_db()
        self.assertEqual((self.vw_user.phone,self.vw_user.role,self.vw_user.username),('777','viewer','vw'))
        for field, value in [('username','new_user'),('password','New!Pass-verification-915')]:
            url = f'/auth/users/set_{field}/'
            payload = {'current_password':'wrong',f'new_{field}':value}
            self.assertEqual(self.client.post(url,payload).status_code,400)
            payload['current_password'] = 'pw'
            resp = self.client.post(url,payload)
            self.assertEqual(resp.status_code,204,resp.data)
        self.vw_user.refresh_from_db()
        self.assertEqual(self.vw_user.username,'new_user')
        self.assertTrue(self.vw_user.check_password('New!Pass-verification-915'))
