import uuid
from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from .models import Event


class EventTests(APITestCase):
    def login_as(self, role, user_id=None):
        # make a token the same way the user service does
        token = AccessToken()
        token['user_id'] = str(user_id or uuid.uuid4())
        token['role'] = role
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')

    def event_data(self, **extra):
        start = timezone.now() + timedelta(days=5)
        data = {'title': 'Concert', 'location': 'Addis', 'status': 'published',
                'start_date': start.isoformat(),
                'end_date': (start + timedelta(hours=2)).isoformat()}
        data.update(extra)
        return data

    def create(self, **extra):
        return self.client.post('/api/events/', self.event_data(**extra), format='json')

    def test_only_organizer_or_admin_creates(self):
        self.assertEqual(self.create().status_code, 401)
        self.login_as('attendee')
        self.assertEqual(self.create().status_code, 403)
        self.login_as('organizer')
        self.assertEqual(self.create().status_code, 201)

    def test_drafts_are_hidden(self):
        self.login_as('organizer')
        event_id = self.create(status='draft').data['id']
        self.client.credentials()
        self.assertEqual(self.client.get('/api/events/').data, [])
        self.assertEqual(self.client.get(f'/api/events/{event_id}/').status_code, 404)

    def test_cannot_edit_someone_elses_event(self):
        self.login_as('organizer')
        event_id = self.create().data['id']
        self.login_as('organizer')
        url = f'/api/events/{event_id}/'
        self.assertEqual(self.client.patch(url, {'title': 'x'}).status_code, 403)
        self.assertEqual(self.client.delete(url).status_code, 403)
        ticket = {'name': 'Free', 'price': 0, 'available_quantity': 5}
        self.assertEqual(self.client.post(url + 'ticket-types/', ticket).status_code, 403)

    def test_bad_dates_price_quantity(self):
        self.login_as('organizer')
        past = (timezone.now() - timedelta(days=1)).isoformat()
        self.assertEqual(self.create(start_date=past).status_code, 400)
        self.assertEqual(self.create(end_date=past).status_code, 400)
        url = f"/api/events/{self.create().data['id']}/ticket-types/"
        for price, qty in [(-1, 5), (10, -5)]:
            data = {'name': 'A', 'price': price, 'available_quantity': qty}
            self.assertEqual(self.client.post(url, data).status_code, 400)
        data = {'name': 'A', 'price': 10, 'available_quantity': 5}
        self.assertEqual(self.client.post(url, data).status_code, 201)

    def test_delete_only_cancels(self):
        self.login_as('organizer')
        event_id = self.create().data['id']
        self.assertEqual(self.client.delete(f'/api/events/{event_id}/').status_code, 204)
        self.assertEqual(Event.objects.get(id=event_id).status, 'cancelled')
