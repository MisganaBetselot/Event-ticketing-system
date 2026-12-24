import uuid

from rest_framework.test import APITestCase

from common.testing import bearer, service

URL = "/api/payments/process/"


class PaymentTests(APITestCase):
    def pay(self, **body):
        body = {"order_id": str(uuid.uuid4()), "amount": "100.00", **body}
        return self.client.post(URL, body, format="json", **service())

    def test_success_has_unique_reference(self):
        first, second = self.pay(), self.pay()
        self.assertEqual(first.status_code, 201)
        self.assertNotEqual(first.json()["data"]["reference"], second.json()["data"]["reference"])

    def test_failure(self):
        response = self.pay(simulate="failure")
        self.assertEqual(response.status_code, 402)
        self.assertEqual(response.json()["data"]["status"], "failed")

    def test_same_order_is_charged_once(self):
        order = str(uuid.uuid4())
        first, again = self.pay(order_id=order), self.pay(order_id=order)
        self.assertEqual(again.status_code, 200)
        self.assertEqual(first.json()["data"]["reference"], again.json()["data"]["reference"])
        self.assertEqual(self.pay(order_id=order, amount="1.00").status_code, 409)
        found = self.client.get(f"/internal/payments/by-order/{order}/", **service())
        self.assertEqual(found.status_code, 200)

    def test_access_and_validation(self):
        body = {"order_id": str(uuid.uuid4()), "amount": "1"}
        self.assertEqual(self.client.post(URL, body, format="json").status_code, 401)
        denied = self.client.post(URL, body, format="json", **bearer("attendee"))
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(self.pay(amount="-1").status_code, 400)
