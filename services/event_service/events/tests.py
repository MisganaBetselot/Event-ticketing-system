import uuid
from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APITestCase
from django.test import override_settings

from .models import Event, TicketType, Reservation
from rest_framework_simplejwt.tokens import AccessToken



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

@override_settings(SERVICE_TOKEN="test-service-token")
class InternalReservationTests(APITestCase):
    def setUp(self):
        self.event = Event.objects.create(
            title="Test Concert",
            description="Test event",
            location="Addis Ababa",
            start_date=timezone.now() + timedelta(days=5),
            end_date=timezone.now() + timedelta(days=5, hours=2),
            organizer_id=uuid.uuid4(),
            status=Event.Status.PUBLISHED,
        )

        self.ticket_type = TicketType.objects.create(
            event=self.event,
            name="Regular",
            price=500,
            available_quantity=10,
        )

        self.reservation_id = uuid.uuid4()

        self.headers = {
            "HTTP_X_SERVICE_TOKEN": "test-service-token"
        }

        self.reserve_url = (
            f"/internal/events/{self.event.id}/reserve/"
        )
        self.release_url = (
            f"/internal/events/{self.event.id}/release/"
        )
        self.confirm_url = (
            f"/internal/events/{self.event.id}/confirm/"
        )

    def reserve(self, quantity=2, reservation_id=None):
        return self.client.post(
            self.reserve_url,
            {
                "ticket_type_id": str(self.ticket_type.id),
                "reservation_id": str(
                    reservation_id or self.reservation_id
                ),
                "quantity": quantity,
                "expires_in_seconds": 600,
            },
            format="json",
            **self.headers,
        )

    def test_reserve_tickets(self):
        response = self.reserve(quantity=2)

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["data"]["quantity"], 2)

        self.assertEqual(
            Reservation.objects.get().status,
            Reservation.Status.RESERVED
        )

    def test_insufficient_tickets_rejected(self):
        response = self.reserve(quantity=11)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(Reservation.objects.count(), 0)

    def test_repeated_reservation_does_not_reserve_twice(self):
        first = self.reserve(quantity=2)
        second = self.reserve(quantity=2)

        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(Reservation.objects.count(), 1)

    def test_confirm_reservation(self):
        self.reserve(quantity=3)

        response = self.client.post(
            self.confirm_url,
            {"reservation_id": str(self.reservation_id)},
            format="json",
            **self.headers,
        )

        self.assertEqual(response.status_code, 200)

        self.ticket_type.refresh_from_db()
        self.assertEqual(self.ticket_type.sold_quantity, 3)

        reservation = Reservation.objects.get()
        self.assertEqual(
            reservation.status,
            Reservation.Status.CONFIRMED
        )

    def test_release_reservation(self):
        self.reserve(quantity=3)

        response = self.client.post(
            self.release_url,
            {"reservation_id": str(self.reservation_id)},
            format="json",
            **self.headers,
        )

        self.assertEqual(response.status_code, 200)

        self.ticket_type.refresh_from_db()
        self.assertEqual(self.ticket_type.sold_quantity, 0)

        reservation = Reservation.objects.get()
        self.assertEqual(
            reservation.status,
            Reservation.Status.RELEASED
        )

    def test_cannot_confirm_twice(self):
        self.reserve(quantity=2)

        first = self.client.post(
            self.confirm_url,
            {"reservation_id": str(self.reservation_id)},
            format="json",
            **self.headers,
        )

        second = self.client.post(
            self.confirm_url,
            {"reservation_id": str(self.reservation_id)},
            format="json",
            **self.headers,
        )

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)

        self.ticket_type.refresh_from_db()
        self.assertEqual(self.ticket_type.sold_quantity, 2)

    def expire(self):
        Reservation.objects.update(expires_at=timezone.now() - timedelta(minutes=1))

    def confirm(self, reservation_id):
        return self.client.post(
            self.confirm_url,
            {"reservation_id": str(reservation_id)},
            format="json",
            **self.headers,
        )

    def test_late_confirm_works_if_seats_are_free(self):
        self.reserve(quantity=2)
        self.expire()
        self.assertEqual(self.confirm(self.reservation_id).status_code, 200)

    def test_late_confirm_rejected_if_seats_were_taken(self):
        self.reserve(quantity=2)
        self.expire()
        self.reserve(quantity=9, reservation_id=uuid.uuid4())
        self.assertEqual(self.confirm(self.reservation_id).status_code, 409)

    def test_edit_and_delete_ticket_type(self):
        token = AccessToken()
        token["user_id"] = str(self.event.organizer_id)
        token["role"] = "organizer"
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        url = f"/api/events/{self.event.id}/ticket-types/{self.ticket_type.id}/"

        self.reserve(quantity=3)
        self.assertEqual(self.client.patch(url, {"available_quantity": 2}).status_code, 400)
        self.assertEqual(self.client.patch(url, {"available_quantity": 3}).status_code, 200)
        self.assertEqual(self.client.delete(url).status_code, 400)
        Reservation.objects.all().delete()
        self.assertEqual(self.client.delete(url).status_code, 204)

    def test_invalid_service_token_rejected(self):
        response = self.client.post(
            self.reserve_url,
            {
                "ticket_type_id": str(self.ticket_type.id),
                "reservation_id": str(self.reservation_id),
                "quantity": 1,
            },
            format="json",
            HTTP_X_SERVICE_TOKEN="wrong-token",
        )

        self.assertEqual(response.status_code, 401)
