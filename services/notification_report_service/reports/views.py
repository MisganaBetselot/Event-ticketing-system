
import logging
from decimal import Decimal

import requests
from django.conf import settings
from django.core.mail import send_mail
from rest_framework import serializers
from rest_framework.views import APIView

from drf_spectacular.utils import (
    extend_schema,
    inline_serializer,
    OpenApiParameter,
    OpenApiExample,
)
from drf_spectacular.types import OpenApiTypes

from common.api import ApiError, ok
from common.auth import HasRole, IsService

from .models import Notification

log = logging.getLogger(__name__)


class PurchaseNoticeSerializer(serializers.Serializer):
    order_id = serializers.UUIDField()
    recipient_id = serializers.CharField(max_length=64)
    email = serializers.EmailField(required=False, allow_blank=True, default="")
    event_title = serializers.CharField(
        required=False,
        allow_blank=True,
        default="your event",
    )
    ticket_ids = serializers.ListField(
        child=serializers.UUIDField(),
        allow_empty=False,
    )
    total_amount = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
    )


class PurchaseNotificationView(APIView):
    authentication_classes = []
    permission_classes = [IsService]

    @extend_schema(
        tags=["Notifications"],
        summary="Send purchase confirmation notification",
        description=(
            "Receives purchase information from another backend service "
            "and creates a purchase confirmation notification. "
            "Requires the X-Service-Token header."
        ),
        request=PurchaseNoticeSerializer,
        parameters=[
            OpenApiParameter(
                name="X-Service-Token",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.HEADER,
                required=True,
                description="Shared service authentication token.",
            ),
        ],
        responses={
            201: inline_serializer(
                name="PurchaseNotificationCreatedResponse",
                fields={
                    "success": serializers.BooleanField(),
                    "data": inline_serializer(
                        name="PurchaseNotificationCreatedData",
                        fields={
                            "id": serializers.UUIDField(),
                            "status": serializers.CharField(),
                        },
                    ),
                },
            ),
            200: inline_serializer(
                name="PurchaseNotificationExistingResponse",
                fields={
                    "success": serializers.BooleanField(),
                    "data": inline_serializer(
                        name="PurchaseNotificationExistingData",
                        fields={
                            "id": serializers.UUIDField(),
                            "status": serializers.CharField(),
                        },
                    ),
                },
            ),
            400: OpenApiTypes.OBJECT,
            403: OpenApiTypes.OBJECT,
        },
        examples=[
            OpenApiExample(
                "Purchase notification request",
                value={
                    "order_id": "11111111-1111-4111-8111-111111111111",
                    "recipient_id": "user-123",
                    "email": "attendee@example.com",
                    "event_title": "Software Engineering Conference",
                    "ticket_ids": [
                        "22222222-2222-4222-8222-222222222222"
                    ],
                    "total_amount": "500.00",
                },
                request_only=True,
            ),
        ],
    )
    def post(self, request):
        serializer = PurchaseNoticeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        message = (
            f"Your purchase of {len(data['ticket_ids'])} ticket(s) for "
            f"{data['event_title'] or 'your event'} is confirmed. "
            f"Total: {data['total_amount']:.2f}. "
            f"Order: {data['order_id']}."
        )

        notice, created = Notification.objects.get_or_create(
            order_id=data["order_id"],
            defaults={
                "recipient_id": data["recipient_id"],
                "email": data["email"],
                "message": message,
                "status": "simulated",
            },
        )

        if created and notice.email:
            try:
                send_mail(
                    "Ticket purchase confirmation",
                    message,
                    None,
                    [notice.email],
                )

                if not settings.EMAIL_BACKEND.endswith(
                    "console.EmailBackend"
                ):
                    notice.status = "sent"

            except Exception:
                log.exception(
                    "Email failed for order %s",
                    notice.order_id,
                )
                notice.status = "failed"

            notice.save(update_fields=["status"])

        return ok(
            {
                "id": str(notice.id),
                "status": notice.status,
            },
            201 if created else 200,
        )


def summarize(rows):
    return {
        "tickets_sold": sum(r["tickets_sold"] for r in rows),
        "total_revenue": f"{sum((Decimal(r['revenue']) for r in rows), Decimal('0')):.2f}",
        "attendance": sum(r["attendance"] for r in rows),
        "remaining_quantity": sum(r["remaining"] for r in rows),
    }


class SummaryView(APIView):
    """Admins see everything; organizers see only their own events."""

    permission_classes = [HasRole("admin", "organizer")]

    @extend_schema(
        tags=["Reports"],
        summary="Get sales and attendance summary",
        description=(
            "Returns ticket sales, total revenue, attendance, remaining "
            "ticket quantity, and breakdown by ticket type. "
            "Admins can see all events. Organizers see their own events."
        ),
        parameters=[
            OpenApiParameter(
                name="event_id",
                type=OpenApiTypes.UUID,
                location=OpenApiParameter.QUERY,
                required=False,
                description="Optional event ID to filter the report.",
            ),
        ],
        responses={
            200: inline_serializer(
                name="ReportSummaryResponse",
                fields={
                    "success": serializers.BooleanField(),
                    "data": inline_serializer(
                        name="ReportSummaryData",
                        fields={
                            "tickets_sold": serializers.IntegerField(),
                            "total_revenue": serializers.CharField(),
                            "attendance": serializers.IntegerField(),
                            "remaining_quantity": serializers.IntegerField(),
                            "by_ticket_type": serializers.ListField(
                                child=serializers.DictField()
                            ),
                        },
                    ),
                },
            ),
            400: OpenApiTypes.OBJECT,
            403: OpenApiTypes.OBJECT,
            503: OpenApiTypes.OBJECT,
        },
    )
    def get(self, request):
        params = {}

        if request.query_params.get("event_id"):
            params["event_id"] = str(
                serializers.UUIDField().run_validation(
                    request.query_params["event_id"]
                )
            )

        if request.user.role == "organizer":
            params["organizer_id"] = request.user.id

        try:
            response = requests.get(
                f"{settings.TICKET_SERVICE_URL}/internal/tickets/stats/",
                params=params,
                headers={
                    "X-Service-Token": settings.SERVICE_TOKEN
                },
                timeout=settings.HTTP_TIMEOUT * 2,
            )

            response.raise_for_status()
            rows = response.json()["data"]

        except (requests.RequestException, ValueError, KeyError):
            raise ApiError(
                "ticket_service_unavailable",
                "Ticket data is unavailable.",
                503,
            )

        return ok(
            {
                **summarize(rows),
                "by_ticket_type": rows,
            }
        )
