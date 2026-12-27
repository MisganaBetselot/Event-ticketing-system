
import secrets
from datetime import timedelta
from uuid import UUID

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone

from rest_framework import serializers
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from drf_spectacular.utils import (
    extend_schema,
    inline_serializer,
    OpenApiParameter,
    OpenApiTypes,
)

from .models import Event, TicketType, Reservation


SERVICE_TOKEN_PARAMETER = OpenApiParameter(
    name="X-Service-Token",
    type=OpenApiTypes.STR,
    location=OpenApiParameter.HEADER,
    required=True,
    description="Internal service authentication token.",
)

RESERVATION_DATA_SCHEMA = inline_serializer(
    name="InternalReservationData",
    fields={
        "reservation_id": serializers.UUIDField(),
        "unit_price": serializers.CharField(),
        "quantity": serializers.IntegerField(),
        "expires_at": serializers.DateTimeField(),
        "status": serializers.CharField(),
    },
)

RESERVATION_SUCCESS_SCHEMA = inline_serializer(
    name="InternalReservationSuccess",
    fields={
        "success": serializers.BooleanField(),
        "data": RESERVATION_DATA_SCHEMA,
    },
)

INTERNAL_ERROR_SCHEMA = inline_serializer(
    name="InternalReservationError",
    fields={
        "success": serializers.BooleanField(),
        "error": inline_serializer(
            name="InternalReservationErrorDetails",
            fields={
                "code": serializers.CharField(),
                "message": serializers.CharField(),
                "details": serializers.DictField(),
            },
        ),
    },
)

RESERVE_REQUEST_SCHEMA = inline_serializer(
    name="ReserveTicketsRequest",
    fields={
        "ticket_type_id": serializers.UUIDField(),
        "reservation_id": serializers.UUIDField(),
        "quantity": serializers.IntegerField(min_value=1),
        "expires_in_seconds": serializers.IntegerField(
            min_value=1,
            required=False,
        ),
    },
)

FINALIZE_REQUEST_SCHEMA = inline_serializer(
    name="FinalizeReservationRequest",
    fields={
        "reservation_id": serializers.UUIDField(),
    },
)


def error_response(code, message, status):
    return Response({
        "success": False,
        "error": {
            "code": code,
            "message": message,
            "details": {}
        }
    }, status=status)


def valid_service_token(request):
    expected = getattr(settings, "SERVICE_TOKEN", "")
    supplied = request.headers.get("X-Service-Token", "")
    return bool(expected and supplied) and secrets.compare_digest(
        expected, supplied
    )


def reservation_data(reservation):
    return {
        "reservation_id": str(reservation.reservation_id),
        "unit_price": str(reservation.unit_price),
        "quantity": reservation.quantity,
        "expires_at": reservation.expires_at.isoformat(),
        "status": reservation.status,
    }


def check_existing_reservation(reservation, event_id, ticket_type_id, quantity):
    if (
        str(reservation.event_id) != str(event_id)
        or str(reservation.ticket_type_id) != str(ticket_type_id)
        or reservation.quantity != quantity
    ):
        return error_response(
            "RESERVATION_ID_CONFLICT",
            "This reservation ID was already used with different details.",
            409
        )

    if reservation.status != Reservation.Status.RESERVED:
        return error_response(
            "RESERVATION_FINALIZED",
            "This reservation has already been finalized.",
            409
        )

    if reservation.expires_at <= timezone.now():
        return error_response(
            "RESERVATION_EXPIRED",
            "This reservation has expired.",
            409
        )

    return Response({
        "success": True,
        "data": reservation_data(reservation)
    }, status=200)


@extend_schema(
    summary="Reserve event tickets",
    description="Temporarily reserves tickets for an event.",
    parameters=[SERVICE_TOKEN_PARAMETER],
    request=RESERVE_REQUEST_SCHEMA,
    responses={
        201: RESERVATION_SUCCESS_SCHEMA,
        200: RESERVATION_SUCCESS_SCHEMA,
        400: INTERNAL_ERROR_SCHEMA,
        401: INTERNAL_ERROR_SCHEMA,
        404: INTERNAL_ERROR_SCHEMA,
        409: INTERNAL_ERROR_SCHEMA,
    },
)
@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def reserve_tickets(request, event_id):
    if not valid_service_token(request):
        return error_response("INVALID_SERVICE_TOKEN", "Invalid service token.", 401)

    try:
        ticket_type_id = UUID(str(request.data.get("ticket_type_id", "")))
        reservation_id = UUID(str(request.data.get("reservation_id", "")))
    except (ValueError, TypeError, AttributeError):
        return error_response("INVALID_ID", "Invalid ticket type or reservation ID.", 400)

    quantity = request.data.get("quantity")
    expires_in = request.data.get("expires_in_seconds", 600)

    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
        return error_response("INVALID_QUANTITY", "Quantity must be a positive integer.", 400)

    if isinstance(expires_in, bool) or not isinstance(expires_in, int) or expires_in <= 0:
        return error_response("INVALID_EXPIRY", "Expiry must be a positive number of seconds.", 400)

    event = get_object_or_404(Event, pk=event_id)

    if event.status != Event.Status.PUBLISHED:
        return error_response("EVENT_NOT_AVAILABLE", "Event is not published.", 409)

    existing = Reservation.objects.filter(pk=reservation_id).first()
    if existing:
        return check_existing_reservation(
            existing, event_id, ticket_type_id, quantity
        )

    try:
        with transaction.atomic():
            ticket_type = get_object_or_404(
                TicketType.objects.select_for_update(),
                pk=ticket_type_id,
                event_id=event_id
            )

            active_reserved = (
                Reservation.objects.filter(
                    ticket_type=ticket_type,
                    status=Reservation.Status.RESERVED,
                    expires_at__gt=timezone.now()
                ).aggregate(total=Sum("quantity"))["total"] or 0
            )

            remaining = (
                ticket_type.available_quantity
                - ticket_type.sold_quantity
                - active_reserved
            )

            if quantity > remaining:
                return error_response(
                    "INSUFFICIENT_TICKETS",
                    "Not enough tickets are available.",
                    409
                )

            now = timezone.now()
            reservation = Reservation.objects.create(
                reservation_id=reservation_id,
                event=event,
                ticket_type=ticket_type,
                quantity=quantity,
                unit_price=ticket_type.price,
                status=Reservation.Status.RESERVED,
                expires_at=now + timedelta(seconds=expires_in)
            )

        return Response({
            "success": True,
            "data": reservation_data(reservation)
        }, status=201)

    except IntegrityError:
        existing = Reservation.objects.filter(pk=reservation_id).first()
        if existing:
            return check_existing_reservation(
                existing, event_id, ticket_type_id, quantity
            )
        raise


def finalize_reservation(request, event_id, action):
    if not valid_service_token(request):
        return error_response("INVALID_SERVICE_TOKEN", "Invalid service token.", 401)

    try:
        reservation_id = UUID(str(request.data.get("reservation_id", "")))
    except (ValueError, TypeError, AttributeError):
        return error_response("INVALID_ID", "Invalid reservation ID.", 400)

    reservation = Reservation.objects.filter(
        pk=reservation_id,
        event_id=event_id
    ).first()

    if not reservation:
        return error_response("RESERVATION_NOT_FOUND", "Reservation not found.", 404)

    with transaction.atomic():
        ticket_type = get_object_or_404(
            TicketType.objects.select_for_update(),
            pk=reservation.ticket_type_id
        )

        reservation = get_object_or_404(
            Reservation.objects.select_for_update(),
            pk=reservation_id,
            event_id=event_id
        )

        if action == "confirm" and reservation.status == Reservation.Status.CONFIRMED:
            return Response({
                "success": True,
                "data": reservation_data(reservation)
            }, status=200)

        if reservation.status != Reservation.Status.RESERVED:
            return error_response(
                "RESERVATION_FINALIZED",
                "Reservation is no longer active.",
                409
            )

        if action == "release" and reservation.expires_at <= timezone.now():
            return error_response(
                "RESERVATION_EXPIRED",
                "Reservation has expired.",
                409
            )

        if action == "confirm":
            held_by_others = (
                Reservation.objects.filter(
                    ticket_type=ticket_type,
                    status=Reservation.Status.RESERVED,
                    expires_at__gt=timezone.now()
                ).exclude(pk=reservation.pk).aggregate(total=Sum("quantity"))["total"] or 0
            )
            needed = ticket_type.sold_quantity + held_by_others + reservation.quantity

            if needed > ticket_type.available_quantity:
                return error_response(
                    "INSUFFICIENT_TICKETS",
                    "Ticket capacity would be exceeded.",
                    409
                )

            ticket_type.sold_quantity += reservation.quantity
            ticket_type.save(update_fields=["sold_quantity"])
            reservation.status = Reservation.Status.CONFIRMED

        else:
            reservation.status = Reservation.Status.RELEASED

        reservation.save(update_fields=["status", "updated_at"])

    return Response({
        "success": True,
        "data": reservation_data(reservation)
    }, status=200)


@extend_schema(
    summary="Release reserved tickets",
    description="Releases an active ticket reservation.",
    parameters=[SERVICE_TOKEN_PARAMETER],
    request=FINALIZE_REQUEST_SCHEMA,
    responses={
        200: RESERVATION_SUCCESS_SCHEMA,
        400: INTERNAL_ERROR_SCHEMA,
        401: INTERNAL_ERROR_SCHEMA,
        404: INTERNAL_ERROR_SCHEMA,
        409: INTERNAL_ERROR_SCHEMA,
    },
)
@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def release_tickets(request, event_id):
    return finalize_reservation(request, event_id, "release")


@extend_schema(
    summary="Confirm reserved tickets",
    description="Confirms a reservation and updates the sold ticket quantity.",
    parameters=[SERVICE_TOKEN_PARAMETER],
    request=FINALIZE_REQUEST_SCHEMA,
    responses={
        200: RESERVATION_SUCCESS_SCHEMA,
        400: INTERNAL_ERROR_SCHEMA,
        401: INTERNAL_ERROR_SCHEMA,
        404: INTERNAL_ERROR_SCHEMA,
        409: INTERNAL_ERROR_SCHEMA,
    },
)
@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def confirm_tickets(request, event_id):
    return finalize_reservation(request, event_id, "confirm")
