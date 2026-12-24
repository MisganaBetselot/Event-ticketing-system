from decimal import Decimal

from rest_framework import serializers
from rest_framework.views import APIView

from common.api import ApiError, fail, ok
from common.auth import HasRole, IsService

from .models import Payment


class ProcessSerializer(serializers.Serializer):
    order_id = serializers.UUIDField()
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0"))
    currency = serializers.RegexField(r"^[A-Z]{3}$", default="ETB")
    payment_method = serializers.ChoiceField(choices=["mock_card", "mock_mobile"], default="mock_card")
    simulate = serializers.ChoiceField(choices=["success", "failure"], default="success")


def as_data(payment):
    return {
        "id": str(payment.id),
        "order_id": str(payment.order_id),
        "reference": payment.reference,
        "amount": f"{payment.amount:.2f}",
        "currency": payment.currency,
        "status": payment.status,
        "failure_reason": payment.failure_reason,
        "sandbox": True,
    }


class ProcessPaymentView(APIView):
    # Called by Ticket Service. Admins may call it to test the sandbox. Attendees may not,
    # so nobody can record a result against another person's order.
    permission_classes = [IsService | HasRole("admin")]

    def post(self, request):
        serializer = ProcessSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        failed = data.pop("simulate") == "failure"
        order_id = data.pop("order_id")
        payment, created = Payment.objects.get_or_create(order_id=order_id, defaults={
            **data,
            "status": "failed" if failed else "success",
            "failure_reason": "Declined by sandbox (simulated)." if failed else "",
        })
        if not created and (payment.amount, payment.currency) != (data["amount"], data["currency"]):
            raise ApiError("payment_conflict", "This order was already processed with another amount.", 409)
        if payment.status == "failed":
            return fail("payment_failed", payment.failure_reason, 402, data=as_data(payment))
        return ok(as_data(payment), 201 if created else 200)


class PaymentByOrderView(APIView):
    authentication_classes = []
    permission_classes = [IsService]

    def get(self, request, order_id):
        payment = Payment.objects.filter(order_id=order_id).first()
        if not payment:
            raise ApiError("payment_not_found", "No payment for this order.", 404)
        return ok(as_data(payment))
