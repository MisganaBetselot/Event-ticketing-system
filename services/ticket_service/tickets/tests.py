
import uuid
from decimal import Decimal
from unittest.mock import patch

import requests
from django.core.management import call_command
from django.test import TransactionTestCase
from rest_framework.test import APIClient

from common.api import ApiError
from common.testing import bearer, service

from . import services
from .models import Order, Ticket, TicketInventory


EVENT, TYPE = uuid.uuid4(), uuid.uuid4()

INFO = {
    "name": "VIP",
    "price": Decimal("100.00"),
    "quantity": 3,
    "event_title": "Demo",
    "organizer_id": "org-1",
}

PAID = ("success", "MOCK-1", "")


@patch("tickets.clients.notify_purchase")
@patch("tickets.clients.fetch_ticket_type", return_value=INFO)
class TicketTests(TransactionTestCase):

    def setUp(self):
        self.client = APIClient()
        self.user_id = str(uuid.uuid4())
        self.auth = bearer("Attendee", self.user_id, "a@example.com")

        self.reserve_patch = patch(
            "tickets.clients.reserve_event_tickets",
            return_value={"unit_price": "100.00"},
        )
        self.reserve_mock = self.reserve_patch.start()
        self.addCleanup(self.reserve_patch.stop)

    def buy(self, quantity=1, **headers):
        body = {
            "event_id": str(EVENT),
            "ticket_type_id": str(TYPE),
            "quantity": quantity,
        }
        return self.client.post(
            "/api/tickets/purchase/",
            body,
            format="json",
            **self.auth,
            **headers,
        )

    @patch("tickets.clients.confirm_event_reservation")
    @patch("tickets.clients.process_payment", return_value=PAID)
    def test_success_issues_unique_tickets_and_qr(
        self, pay, confirm, fetch, notify
    ):
        response = self.buy(2)

        self.assertEqual(response.status_code, 201, response.content)

        tickets = response.json()["data"]["tickets"]
        self.assertEqual(len({t["qr_token"] for t in tickets}), 2)
        self.assertTrue(
            tickets[0]["qr_code"].startswith("data:image/png;base64,")
        )
        self.assertEqual(
            response.json()["data"]["total_amount"], "200.00"
        )

        confirm.assert_called_once()
        notify.assert_called_once()

        mine = self.client.get(
            "/api/tickets/my/", **self.auth
        ).json()["data"]
        self.assertEqual(len(mine), 2)

        other = self.client.get(
            "/api/tickets/my/", **bearer("attendee")
        ).json()["data"]
        self.assertEqual(other, [])

    @patch("tickets.clients.release_event_reservation")
    @patch(
        "tickets.clients.process_payment",
        return_value=("failed", "MOCK-2", "Declined"),
    )
    def test_failed_payment_releases_stock(
        self, pay, release, fetch, notify
    ):
        response = self.buy(2)

        self.assertEqual(response.status_code, 402)
        self.assertEqual(Ticket.objects.count(), 0)
        self.assertEqual(TicketInventory.objects.get().held, 0)

        release.assert_called_once()
        notify.assert_not_called()

    @patch("tickets.clients.confirm_event_reservation")
    @patch("tickets.clients.process_payment", return_value=PAID)
    def test_cannot_oversell(self, pay, confirm, fetch, notify):
        from . import clients

        calls = {"count": 0}

        def reserve_side_effect(*args, **kwargs):
            calls["count"] += 1
            if calls["count"] > 1:
                raise ApiError(
                    "sold_out",
                    "Not enough tickets available.",
                    409,
                )
            return {"unit_price": "100.00"}

        with patch.object(
            clients,
            "reserve_event_tickets",
            side_effect=reserve_side_effect,
        ):
            self.assertEqual(self.buy(3).status_code, 201)
            response = self.buy(1)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.json()["error"]["code"], "sold_out"
        )
        self.assertEqual(pay.call_count, 1)

    def test_concurrent_reservations_delegate_stock_control(
        self, fetch, notify
    ):
        from . import clients

        attempts = []

        def reserve_side_effect(*args, **kwargs):
            attempts.append(args)
            return {"unit_price": "100.00"}

        with patch.object(
            clients,
            "reserve_event_tickets",
            side_effect=reserve_side_effect,
        ):
            for _ in range(10):
                services.reserve(
                    type(
                        "User",
                        (),
                        {
                            "id": str(uuid.uuid4()),
                            "email": "test@example.com",
                        },
                    )(),
                    EVENT,
                    TYPE,
                    1,
                    INFO,
                    None,
                )

        self.assertEqual(len(attempts), 10)
        self.assertEqual(TicketInventory.objects.get().held, 0)

    @patch("tickets.clients.confirm_event_reservation")
    @patch("tickets.clients.process_payment", return_value=PAID)
    def test_idempotency_key_prevents_double_purchase(
        self, pay, confirm, fetch, notify
    ):
        first = self.buy(HTTP_IDEMPOTENCY_KEY="abc")
        second = self.buy(HTTP_IDEMPOTENCY_KEY="abc")

        self.assertEqual(
            (first.status_code, second.status_code), (201, 200)
        )
        self.assertEqual((Order.objects.count(), pay.call_count), (1, 1))
        self.assertEqual(
            self.buy(2, HTTP_IDEMPOTENCY_KEY="abc").status_code, 409
        )

    @patch("tickets.clients.confirm_event_reservation")
    @patch(
        "tickets.clients.lookup_payment",
        return_value=PAID,
    )
    @patch(
        "tickets.clients.process_payment",
        return_value=("unknown", "", ""),
    )
    def test_unknown_payment_stays_pending_then_reconciles(
        self, pay, lookup, confirm, fetch, notify
    ):
        self.assertEqual(self.buy().status_code, 202)

        order = Order.objects.get()
        self.assertEqual(order.status, Order.Status.PENDING)
        self.assertEqual(Ticket.objects.count(), 0)

        call_command(
            "reconcile_orders",
            minutes=0,
            verbosity=0,
            stdout=__import__("io").StringIO(),
        )

        self.assertEqual(Ticket.objects.count(), 1)
        confirm.assert_called_once()

    def test_auth_and_validation(self, fetch, notify):
        self.assertEqual(
            self.client.get("/api/tickets/my/").status_code, 401
        )
        self.assertEqual(self.buy(0).status_code, 400)

        self.auth = bearer("organizer")
        self.assertEqual(self.buy().status_code, 403)

    def check_in(self, token, scan_id=None):
        body = {
            "qr_token": token,
            "staff_id": "staff",
            "scan_id": str(scan_id or uuid.uuid4()),
        }
        return self.client.post(
            "/internal/tickets/check-in/",
            body,
            format="json",
            **service(),
        )

    @patch("tickets.clients.confirm_event_reservation")
    @patch("tickets.clients.process_payment", return_value=PAID)
    def test_check_in_once_and_stats(
        self, pay, confirm, fetch, notify
    ):
        response = self.buy(2)
        self.assertEqual(response.status_code, 201, response.content)

        token = response.json()["data"]["tickets"][0]["qr_token"]
        scan = uuid.uuid4()

        self.assertEqual(self.check_in(token, scan).status_code, 200)
        self.assertEqual(self.check_in(token, scan).status_code, 200)
        self.assertEqual(self.check_in(token).status_code, 409)
        self.assertEqual(self.check_in("nope").status_code, 404)

        self.assertEqual(
            self.client.post(
                "/internal/tickets/check-in/"
            ).status_code,
            403,
        )

        row = self.client.get(
            "/internal/tickets/stats/", **service()
        ).json()["data"][0]

        self.assertEqual(
            (
                row["tickets_sold"],
                row["revenue"],
                row["attendance"],
                row["remaining"],
            ),
            (2, "200.00", 1, 1),
        )


class EventContractTests(TransactionTestCase):

    def event(self, **extra):
        return {
            "title": "Demo",
            "status": "published",
            "organizer_id": "o",
            "ticket_types": [
                {
                    "id": str(TYPE),
                    "name": "VIP",
                    "price": "50",
                    "quantity": 5,
                }
            ],
            **extra,
        }

    def test_reads_and_rejects_event_data(self):
        from . import clients

        with patch(
            "tickets.clients.fetch_event",
            return_value=self.event(),
        ):
            self.assertEqual(
                clients.fetch_ticket_type(EVENT, TYPE)["price"],
                Decimal("50.00"),
            )
            with self.assertRaises(ApiError):
                clients.fetch_ticket_type(EVENT, uuid.uuid4())

        with patch(
            "tickets.clients.fetch_event",
            return_value=self.event(status="draft"),
        ):
            with self.assertRaises(ApiError):
                clients.fetch_ticket_type(EVENT, TYPE)

        with patch(
            "tickets.clients.requests.get",
            side_effect=requests.ConnectionError,
        ):
            with self.assertRaises(ApiError) as caught:
                clients.fetch_event(EVENT)

        self.assertEqual(caught.exception.status_code, 503)
