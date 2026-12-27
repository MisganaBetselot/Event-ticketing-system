
import uuid

from django.db import transaction
from django.db.models import Count, DecimalField, Q, Sum, Value
from django.db.models.functions import Coalesce
from rest_framework import serializers
from rest_framework.views import APIView

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiParameter,
    extend_schema,
    inline_serializer,
)

from common.api import ApiError, fail, ok
from common.auth import HasRole, IsService

from . import clients, services
from .models import Order, Ticket, TicketInventory
from .serializers import (
    CheckInSerializer,
    OrderSerializer,
    PurchaseSerializer,
    TicketSerializer,
)


# Standard error response
ErrorResponse = inline_serializer(
    name="TicketServiceErrorResponse",
    fields={
        "success": serializers.BooleanField(),
        "error": inline_serializer(
            name="TicketServiceError",
            fields={
                "code": serializers.CharField(),
                "message": serializers.CharField(),
                "details": serializers.JSONField(allow_null=True),
            },
        ),
    },
)


# Purchase response
PurchaseResponse = inline_serializer(
    name="PurchaseSuccessResponse",
    fields={
        "success": serializers.BooleanField(),
        "data": OrderSerializer(),
    },
)


# My tickets response
TicketListResponse = inline_serializer(
    name="MyTicketsSuccessResponse",
    fields={
        "success": serializers.BooleanField(),
        "data": TicketSerializer(many=True),
    },
)


# Single ticket response
TicketDetailResponse = inline_serializer(
    name="TicketDetailSuccessResponse",
    fields={
        "success": serializers.BooleanField(),
        "data": TicketSerializer(),
    },
)


# Check-in response
CheckInResponse = inline_serializer(
    name="CheckInSuccessResponse",
    fields={
        "success": serializers.BooleanField(),
        "data": inline_serializer(
            name="CheckInResult",
            fields={
                "ticket_id": serializers.UUIDField(),
                "event_id": serializers.UUIDField(),
                "event_title": serializers.CharField(),
                "ticket_type": serializers.CharField(),
                "checked_in_at": serializers.CharField(),
            },
        ),
    },
)


# Ticket statistics response
StatsResponse = inline_serializer(
    name="TicketStatsSuccessResponse",
    fields={
        "success": serializers.BooleanField(),
        "data": serializers.ListField(
            child=inline_serializer(
                name="TicketStatsItem",
                fields={
                    "event_id": serializers.UUIDField(),
                    "event_title": serializers.CharField(),
                    "ticket_type_id": serializers.UUIDField(),
                    "ticket_type": serializers.CharField(),
                    "tickets_sold": serializers.IntegerField(),
                    "revenue": serializers.CharField(),
                    "attendance": serializers.IntegerField(),
                    "remaining": serializers.IntegerField(),
                },
            ),
        ),
    },
)


# Internal service authentication header
SERVICE_TOKEN_HEADER = OpenApiParameter(
    name="X-Service-Token",
    type=OpenApiTypes.STR,
    location=OpenApiParameter.HEADER,
    required=True,
    description="Shared service-to-service authentication token.",
)


def my_tickets(user):
    return (
        Ticket.objects.filter(order__attendee_id=user.id)
        .select_related("order__inventory")
        .order_by("-created_at", "id")
    )


class PurchaseView(APIView):
    permission_classes = [HasRole("attendee")]

    @extend_schema(
        tags=["Ticketing"],
        summary="Purchase tickets",
        description=(
            "Reserve ticket inventory, process a mock payment, "
            "and issue tickets after successful confirmation. "
            "An optional Idempotency-Key prevents duplicate purchases."
        ),
        request=PurchaseSerializer,
        parameters=[
            OpenApiParameter(
                name="Idempotency-Key",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.HEADER,
                required=False,
                description="Optional key, limited to 64 characters.",
            ),
        ],
        responses={
            200: PurchaseResponse,
            201: PurchaseResponse,
            202: PurchaseResponse,
            400: ErrorResponse,
            402: ErrorResponse,
        },
    )
    def post(self, request):
        serializer = PurchaseSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        key = request.headers.get("Idempotency-Key") or None

        if key and len(key) > 64:
            raise ApiError(
                "validation_error",
                "Idempotency-Key is limited to 64 characters.",
            )

        data = serializer.validated_data

        order, created = services.purchase(
            request.user,
            data,
            request.headers.get("Authorization"),
            key,
        )

        if not created and (
            str(order.inventory.ticket_type_id),
            order.quantity,
        ) != (
            str(data["ticket_type_id"]),
            data["quantity"],
        ):
            raise ApiError(
                "key_reused",
                "Idempotency-Key was used for a different purchase.",
                409,
            )

        body = OrderSerializer(order).data

        if order.status == Order.Status.PAID:
            return ok(body, 201 if created else 200)

        if order.status == Order.Status.FAILED:
            return fail(
                "payment_failed",
                order.failure_reason,
                402,
                data=body,
            )

        return ok(body, 202)


class MyTicketsView(APIView):

    @extend_schema(
        tags=["Ticketing"],
        summary="Get my tickets",
        description="Return tickets belonging to the authenticated attendee.",
        responses={
            200: TicketListResponse,
            401: ErrorResponse,
        },
    )
    def get(self, request):
        return ok(
            TicketSerializer(my_tickets(request.user), many=True).data
        )


class TicketDetailView(APIView):

    @extend_schema(
        tags=["Ticketing"],
        summary="Get ticket details",
        description="Return details of a ticket owned by the authenticated attendee.",
        responses={
            200: TicketDetailResponse,
            401: ErrorResponse,
            404: ErrorResponse,
        },
    )
    def get(self, request, ticket_id):
        ticket = my_tickets(request.user).filter(id=ticket_id).first()

        if not ticket:
            raise ApiError("not_found", "Ticket not found.", 404)

        return ok(TicketSerializer(ticket).data)


class CheckInView(APIView):
    authentication_classes = []
    permission_classes = [IsService]

    @extend_schema(
        tags=["Internal Check-in"],
        summary="Validate and check in a ticket",
        description="Internal endpoint for authorized gate/check-in services.",
        request=CheckInSerializer,
        parameters=[SERVICE_TOKEN_HEADER],
        responses={
            200: CheckInResponse,
            400: ErrorResponse,
            403: ErrorResponse,
        },
    )
    def post(self, request):
        serializer = CheckInSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        ticket, inventory = services.check_in(
            **serializer.validated_data
        )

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

    @extend_schema(
        tags=["Internal Reporting"],
        summary="Get ticket sales and attendance statistics",
        description=(
            "Return ticket sales, revenue, attendance, and remaining "
            "inventory. Results can be filtered by organizer_id or event_id."
        ),
        parameters=[
            SERVICE_TOKEN_HEADER,
            OpenApiParameter(
                name="organizer_id",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                required=False,
                description="Filter statistics by organizer.",
            ),
            OpenApiParameter(
                name="event_id",
                type=OpenApiTypes.UUID,
                location=OpenApiParameter.QUERY,
                required=False,
                description="Filter statistics by event.",
            ),
        ],
        responses={
            200: StatsResponse,
            400: ErrorResponse,
            403: ErrorResponse,
        },
    )
    def get(self, request):
        inventories = TicketInventory.objects.all()

        organizer_id = request.query_params.get("organizer_id")
        event_id = request.query_params.get("event_id")

        if event_id:
            try:
                event_id = uuid.UUID(event_id)
            except ValueError:
                raise ApiError(
                    "validation_error",
                    "event_id must be a UUID.",
                )

            _sync_event(event_id)
            inventories = inventories.filter(event_id=event_id)

        if organizer_id:
            inventories = inventories.filter(
                organizer_id=organizer_id
            )

        paid = Q(orders__status=Order.Status.PAID)
        money = DecimalField(max_digits=14, decimal_places=2)

        # Separate aggregation prevents joins from multiplying revenue.
        sales = inventories.annotate(
            sold=Coalesce(
                Sum("orders__quantity", filter=paid),
                0,
            ),
            revenue=Coalesce(
                Sum("orders__total_amount", filter=paid),
                Value(0),
                output_field=money,
            ),
        ).order_by("event_title", "name")

        attended = dict(
            Ticket.objects.filter(
                status=Ticket.Status.USED,
                order__inventory__in=inventories,
            )
            .values_list("order__inventory_id")
            .annotate(n=Count("id"))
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
