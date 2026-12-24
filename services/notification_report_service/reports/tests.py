import uuid
from unittest.mock import Mock, patch

import requests
from django.core import mail
from rest_framework.test import APITestCase

from common.testing import bearer, service

ROW = {"tickets_sold": 2, "revenue": "200.00", "attendance": 1, "remaining": 8}


class ReportTests(APITestCase):
    @patch("reports.views.requests.get")
    def test_totals(self, get):
        get.return_value = Mock(json=Mock(return_value={"data": [ROW, ROW]}))
        data = self.client.get("/api/reports/summary/", **bearer("admin")).json()["data"]
        self.assertEqual(
            (data["tickets_sold"], data["total_revenue"], data["attendance"], data["remaining_quantity"]),
            (4, "400.00", 2, 16))

    @patch("reports.views.requests.get")
    def test_organizer_is_scoped(self, get):
        get.return_value = Mock(json=Mock(return_value={"data": []}))
        organizer = str(uuid.uuid4())
        self.client.get("/api/reports/summary/", **bearer("organizer", organizer))
        self.assertEqual(get.call_args.kwargs["params"], {"organizer_id": organizer})

    @patch("reports.views.requests.get", side_effect=requests.ConnectionError)
    def test_failures(self, get):
        self.assertEqual(self.client.get("/api/reports/summary/", **bearer("admin")).status_code, 503)
        self.assertEqual(self.client.get("/api/reports/summary/", **bearer("attendee")).status_code, 403)

    def test_notification_is_sent_once(self):
        body = {"order_id": str(uuid.uuid4()), "recipient_id": "u", "email": "a@example.com",
                "ticket_ids": [str(uuid.uuid4())], "total_amount": "100.00"}
        url = "/internal/notifications/purchase/"
        for expected in (201, 200):
            self.assertEqual(self.client.post(url, body, format="json", **service()).status_code, expected)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(self.client.post(url, body, format="json").status_code, 403)
