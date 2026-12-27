
from decimal import Decimal
from uuid import UUID

from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
    inline_serializer,
)
from rest_framework import serializers
from rest_framework.views import APIView

from common.api import ApiError, fail, ok
from common.auth import HasRole, IsService

from .models import Payment


class ProcessSerializer(serializers.Serializer):
    order_id = serializers.UUIDField()
    amount = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0"),
    )
    currency = serializers.RegexField(
        r"^[A-Z]{3}$",
        default="ETB",
    )
    payment_method = serializers.ChoiceField(
        choices=["mock_card", "mock_mobile"],
        default="mock_card",
    )
    simulate = serializers.ChoiceField(
        choices=["success", "failure"],
        default="success",
    )


PaymentDataSerializer = inline_serializer(
    name="PaymentData",
    fields={
        "id": serializers.UUIDField(),
        "order_id": serializers.UUIDField(),
        "reference": serializers.CharField(),
        "amount": serializers.CharField(),
        "currency": serializers.CharField(),
        "status": serializers.CharField(),
        "failure_reason": serializers.CharField(allow_blank=True),
        "sandbox": serializers.BooleanField(),
    },
)

SuccessResponse = inline_serializer(
    name="PaymentSuccessResponse",
    fields={
        "success": serializers.BooleanField(),
        "data": PaymentDataSerializer,
    },
)

ErrorResponse = inline_serializer(
    name="PaymentErrorResponse",
    fields={
        "success": serializers.BooleanField(),
        "error": inline_serializer(
            name="PaymentError",
            fields={
                "code": serializers.CharField(),
                "message": serializers.CharField(),
                "details": serializers.JSONField(allow_null=True),
            },
        ),
    },
)

SERVICE_TOKEN_HEADER = OpenApiParameter(
    name="X-Service-Token",
    type=str,
    location=OpenApiParameter.HEADER,
    required=True,
    description="Shared service-to-service authentication token.",
)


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
    # Called by Ticket Service. Admins may call it to test the sandbox.
    # Attendees may not record results against another person's order.
    permission_classes = [IsService | HasRole("admin")]

    @extend_schema(
        tags=["Payments"],
        summary="Process a sandbox payment",
        description=(
            "Processes a simulated card or mobile payment. "
            "No real money is transferred."
        ),
        request=ProcessSerializer,
        responses={
            200: SuccessResponse,
            201: SuccessResponse,
            402: OpenApiResponse(
                response=ErrorResponse,
                description="Simulated payment failure.",
            ),
            400: OpenApiResponse(
                response=ErrorResponse,
                description="Invalid payment request.",
            ),
            409: OpenApiResponse(
                response=ErrorResponse,
                description="Payment already exists with a different amount.",
            ),
        },
    )
    def post(self, request):
        serializer = ProcessSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = dict(serializer.validated_data)
        failed = data.pop("simulate") == "failure"
        order_id = data.pop("order_id")

        payment, created = Payment.objects.get_or_create(
            order_id=order_id,
            defaults={
                **data,
                "status": "failed" if failed else "success",
                "failure_reason": (
                    "Declined by sandbox (simulated)." if failed else ""
                ),
            },
        )

        if not created and (
            payment.amount,
            payment.currency,
        ) != (data["amount"], data["currency"]):
            raise ApiError(
                "payment_conflict",
                "This order was already processed with another amount.",
                409,
            )

        if payment.status == "failed":
            return fail(
                "payment_failed",
                payment.failure_reason,
                402,
                data=as_data(payment),
            )

        return ok(as_data(payment), 201 if created else 200)


class PaymentByOrderView(APIView):
    authentication_classes = []
    permission_classes = [IsService]

    @extend_schema(
        tags=["Internal Payments"],
        summary="Get payment by order ID",
        description="Internal endpoint for authorized backend services.",
        parameters=[SERVICE_TOKEN_HEADER],
        responses={
            200: SuccessResponse,
            404: OpenApiResponse(
                response=ErrorResponse,
                description="No payment exists for the specified order.",
            ),
            403: OpenApiResponse(
                response=ErrorResponse,
                description="Invalid service credentials.",
            ),
        },
    )
    def get(self, request, order_id: UUID):
        payment = Payment.objects.filter(order_id=order_id).first()

        if not payment:
            raise ApiError(
                "payment_not_found",
                "No payment for this order.",
                404,
            )

        return ok(as_data(payment))
