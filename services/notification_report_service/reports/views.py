import logging
from decimal import Decimal

import requests
from django.conf import settings
from django.core.mail import send_mail
from rest_framework import serializers
from rest_framework.views import APIView

from common.api import ApiError, ok
from common.auth import HasRole, IsService

from .models import Notification

log = logging.getLogger(__name__)


class PurchaseNoticeSerializer(serializers.Serializer):
    order_id = serializers.UUIDField()
    recipient_id = serializers.CharField(max_length=64)
    email = serializers.EmailField(required=False, allow_blank=True, default="")
    event_title = serializers.CharField(required=False, allow_blank=True, default="your event")
    ticket_ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=False)
    total_amount = serializers.DecimalField(max_digits=12, decimal_places=2)


class PurchaseNotificationView(APIView):
    authentication_classes = []
    permission_classes = [IsService]

    def post(self, request):
        serializer = PurchaseNoticeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        message = (f"Your purchase of {len(data['ticket_ids'])} ticket(s) for "
                   f"{data['event_title'] or 'your event'} is confirmed. "
                   f"Total: {data['total_amount']:.2f}. Order: {data['order_id']}.")
        notice, created = Notification.objects.get_or_create(order_id=data["order_id"], defaults={
            "recipient_id": data["recipient_id"], "email": data["email"],
            "message": message, "status": "simulated",
        })
        if created and notice.email:
            try:
                send_mail("Ticket purchase confirmation", message, None, [notice.email])
                if not settings.EMAIL_BACKEND.endswith("console.EmailBackend"):
                    notice.status = "sent"
            except Exception:  # any mail backend error
                log.exception("Email failed for order %s", notice.order_id)
                notice.status = "failed"
            notice.save(update_fields=["status"])
        return ok({"id": str(notice.id), "status": notice.status}, 201 if created else 200)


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

    def get(self, request):
        params = {}
        if request.query_params.get("event_id"):
            params["event_id"] = str(serializers.UUIDField().run_validation(request.query_params["event_id"]))
        if request.user.role == "organizer":
            params["organizer_id"] = request.user.id
        try:
            response = requests.get(
                f"{settings.TICKET_SERVICE_URL}/internal/tickets/stats/", params=params,
                headers={"X-Service-Token": settings.SERVICE_TOKEN}, timeout=settings.HTTP_TIMEOUT * 2,
            )
            response.raise_for_status()
            rows = response.json()["data"]
        except (requests.RequestException, ValueError, KeyError):
            raise ApiError("ticket_service_unavailable", "Ticket data is unavailable.", 503)
        return ok({**summarize(rows), "by_ticket_type": rows})
