import uuid
from unittest.mock import Mock, patch

import requests
from rest_framework.test import APITestCase

from common.testing import bearer

from .models import CheckIn

URL = "/api/checkin/scan/"


def reply(status, body):
    return Mock(status_code=status, json=Mock(return_value=body))


def accepted(ticket_id):
    return reply(200, {"success": True, "data": {
        "ticket_id": ticket_id, "event_id": str(uuid.uuid4()), "event_title": "Demo",
        "ticket_type": "VIP", "checked_in_at": "2026-12-24T10:00:00+00:00"}})


class ScanTests(APITestCase):
    def setUp(self):
        self.auth = bearer("Gate Staff")

    def scan(self):
        return self.client.post(URL, {"qr_token": "tok"}, format="json", **self.auth)

    @patch("checkins.views.requests.post")
    def test_valid_scan_records_time_and_staff(self, post):
        post.return_value = accepted(str(uuid.uuid4()))
        response = self.scan()
        self.assertEqual(response.status_code, 200, response.content)
        record = CheckIn.objects.get()
        self.assertEqual(record.result, "accepted")
        self.assertIsNotNone(record.checked_in_at)
        self.assertEqual(record.gate_staff_id, response.json()["data"]["gate_staff_id"])

    @patch("checkins.views.requests.post")
    def test_invalid_and_used_are_rejected(self, post):
        for status, code in [(404, "invalid_ticket"), (409, "already_used")]:
            post.return_value = reply(status, {"error": {"code": code, "message": "no"}})
            response = self.scan()
            self.assertEqual((response.status_code, response.json()["error"]["code"]), (status, code))
        self.assertEqual(CheckIn.objects.filter(result="rejected").count(), 2)

    @patch("checkins.views.requests.post")
    def test_database_blocks_second_acceptance(self, post):
        post.return_value = accepted(str(uuid.uuid4()))
        self.assertEqual(self.scan().status_code, 200)
        self.assertEqual(self.scan().status_code, 409)

    @patch("checkins.views.requests.post")
    def test_retry_after_timeout_reuses_scan_id(self, post):
        post.side_effect = requests.Timeout
        self.assertEqual(self.scan().status_code, 503)
        post.side_effect = None
        post.return_value = accepted(str(uuid.uuid4()))
        self.assertEqual(self.scan().status_code, 200)
        first, second = (call.kwargs["json"]["scan_id"] for call in post.call_args_list)
        self.assertEqual(first, second)

    def test_only_gate_staff(self):
        self.auth = bearer("attendee")
        self.assertEqual(self.scan().status_code, 403)
