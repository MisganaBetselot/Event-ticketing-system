import uuid

from django.db import transaction
from django.db.models import Count, DecimalField, Q, Sum, Value
from django.db.models.functions import Coalesce
from rest_framework.views import APIView

from common.api import ApiError, fail, ok
from common.auth import HasRole, IsService

from . import clients, services
from .models import Order, Ticket, TicketInventory
from .serializers import CheckInSerializer, OrderSerializer, PurchaseSerializer, TicketSerializer


def my_tickets(user):
    return (Ticket.objects.filter(order__attendee_id=user.id)
            .select_related("order__inventory").order_by("-created_at", "id"))


class PurchaseView(APIView):
    permission_classes = [HasRole("attendee")]

    def post(self, request):
        serializer = PurchaseSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        key = request.headers.get("Idempotency-Key") or None
        if key and len(key) > 64:
            raise ApiError("validation_error", "Idempotency-Key is limited to 64 characters.")
        data = serializer.validated_data
        order, created = services.purchase(
            request.user, data, request.headers.get("Authorization"), key
        )
        if not created and (str(order.inventory.ticket_type_id), order.quantity) != (
            str(data["ticket_type_id"]), data["quantity"]
        ):
            raise ApiError("key_reused", "Idempotency-Key was used for a different purchase.", 409)
        body = OrderSerializer(order).data
        if order.status == Order.Status.PAID:
            return ok(body, 201 if created else 200)
        if order.status == Order.Status.FAILED:
            return fail("payment_failed", order.failure_reason, 402, data=body)
        return ok(body, 202)  # payment outcome unknown; stock stays reserved


class MyTicketsView(APIView):
    def get(self, request):
        return ok(TicketSerializer(my_tickets(request.user), many=True).data)


class TicketDetailView(APIView):
    def get(self, request, ticket_id):
        ticket = my_tickets(request.user).filter(id=ticket_id).first()
        if not ticket:
            raise ApiError("not_found", "Ticket not found.", 404)
        return ok(TicketSerializer(ticket).data)


class CheckInView(APIView):
    authentication_classes = []
    permission_classes = [IsService]

    def post(self, request):
        serializer = CheckInSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ticket, inventory = services.check_in(**serializer.validated_data)
        return ok({
            "ticket_id": str(ticket.id),
            "event_id": str(inventory.event_id),
            "event_title": inventory.event_title,
            "ticket_type": inventory.name,
            "checked_in_at": ticket.used_at.isoformat(),
        })


def _sync_event(event_id):
    """Pull unsold ticket types so reports show their remaining stock. Best effort."""
    try:
        event = clients.fetch_event(event_id)
        for item in event.get("ticket_types") or []:
            type_id = uuid.UUID(str(item.get("id")))
            info = clients.fetch_ticket_type(event_id, type_id)
            with transaction.atomic():
                services.sync_inventory(event_id, type_id, info)
    except (ApiError, ValueError):
        pass


class StatsView(APIView):
    authentication_classes = []
    permission_classes = [IsService]

    def get(self, request):
        inventories = TicketInventory.objects.all()
        organizer_id = request.query_params.get("organizer_id")
        event_id = request.query_params.get("event_id")
        if event_id:
            try:
                event_id = uuid.UUID(event_id)
            except ValueError:
                raise ApiError("validation_error", "event_id must be a UUID.")
            _sync_event(event_id)
            inventories = inventories.filter(event_id=event_id)
        if organizer_id:
            inventories = inventories.filter(organizer_id=organizer_id)

        paid = Q(orders__status=Order.Status.PAID)
        money = DecimalField(max_digits=14, decimal_places=2)
        # Orders and tickets are aggregated separately so the joins don't multiply revenue.
        sales = inventories.annotate(
            sold=Coalesce(Sum("orders__quantity", filter=paid), 0),
            revenue=Coalesce(Sum("orders__total_amount", filter=paid), Value(0), output_field=money),
        ).order_by("event_title", "name")
        attended = dict(
            Ticket.objects.filter(status=Ticket.Status.USED, order__inventory__in=inventories)
            .values_list("order__inventory_id").annotate(n=Count("id"))
        )
        return ok([{
            "event_id": str(i.event_id),
            "event_title": i.event_title,
            "ticket_type_id": str(i.ticket_type_id),
            "ticket_type": i.name,
            "tickets_sold": i.sold,
            "revenue": f"{i.revenue:.2f}",
            "attendance": attended.get(i.ticket_type_id, 0),
            "remaining": max(i.total - i.sold, 0),
        } for i in sales])
