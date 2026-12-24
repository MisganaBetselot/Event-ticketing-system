
"""Purchase flow: Event Service owns reservations; Ticket Service owns orders and tickets."""
from decimal import Decimal

from django.db import IntegrityError, transaction

from common.api import ApiError

from . import clients
from .models import Order, Ticket, TicketInventory


def sync_inventory(event_id, ticket_type_id, info):
    """Refresh local display/reporting information, not authoritative stock."""
    TicketInventory.objects.get_or_create(
        ticket_type_id=ticket_type_id,
        defaults={"event_id": event_id, "name": info["name"], "total": info["quantity"]},
    )
    inventory = TicketInventory.objects.select_for_update().get(ticket_type_id=ticket_type_id)
    if inventory.event_id != event_id:
        raise ApiError("ticket_type_not_found", "Ticket type not found for this event.", 404)
    inventory.total = info["quantity"]
    inventory.name = info["name"]
    inventory.event_title = info["event_title"]
    inventory.organizer_id = info["organizer_id"]
    inventory.save()
    return inventory


def reserve(user, event_id, ticket_type_id, quantity, info, key):
    # Create the order first so its UUID can also identify the Event Service reservation.
    with transaction.atomic():
        inventory = sync_inventory(event_id, ticket_type_id, info)
        order = Order.objects.create(
            attendee_id=user.id,
            attendee_email=user.email,
            inventory=inventory,
            quantity=quantity,
            unit_price=info["price"],
            total_amount=info["price"] * quantity,
            idempotency_key=key,
        )

    try:
        reservation = clients.reserve_event_tickets(
            event_id, ticket_type_id, order.id, quantity
        )
    except ApiError as error:
        # A 4xx means nothing was reserved and nobody paid, so drop the order.
        # After a timeout or 5xx we don't know, so reconcile_orders settles it later.
        if error.status_code < 500:
            order.delete()
        raise

    # Use the price snapshot returned by Event Service.
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.id)
        order.unit_price = Decimal(reservation["unit_price"])
        order.total_amount = order.unit_price * order.quantity
        order.save(update_fields=["unit_price", "total_amount"])

    return order


def settle(order_id, outcome, reference="", reason=""):
    """Confirm or release Event Service stock before finalizing the order."""
    order = Order.objects.get(pk=order_id)

    if order.status != Order.Status.PENDING or outcome == "unknown":
        return order

    event_id = order.inventory.event_id

    if outcome == "success":
        # If confirmation fails, leave the order pending; do not issue tickets.
        try:
            clients.confirm_event_reservation(event_id, order.id)
        except ApiError as error:
            if error.code != "INSUFFICIENT_TICKETS":
                raise
            outcome = "failed"
            reason = "Sold out before the payment was confirmed. A refund is needed."
    else:
        try:
            clients.release_event_reservation(event_id, order.id)
        except ApiError as error:
            # nothing is being held, so the order can still be closed
            if error.code not in ("RESERVATION_NOT_FOUND", "RESERVATION_EXPIRED"):
                raise

    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order_id)
        if order.status != Order.Status.PENDING:
            return order

        order.payment_reference = reference

        if outcome == "success":
            order.status = Order.Status.PAID
            Ticket.objects.bulk_create(
                Ticket(order=order) for _ in range(order.quantity)
            )
            transaction.on_commit(
                lambda: clients.notify_purchase(
                    order, order.tickets.values_list("id", flat=True)
                )
            )
        else:
            order.status = Order.Status.FAILED
            order.failure_reason = reason or "Payment was not completed."

        order.save()

    return order


def purchase(user, data, auth_header, key):
    """Returns (order, created)."""
    if key:
        existing = Order.objects.filter(
            attendee_id=user.id, idempotency_key=key
        ).first()

        if existing:
            if existing.status != Order.Status.PENDING:
                return existing, False

            # Repeating this call with the same order UUID is safe.
            # Event Service returns the existing reservation instead of reserving twice.
            clients.reserve_event_tickets(
                existing.inventory.event_id,
                existing.inventory.ticket_type_id,
                existing.id,
                existing.quantity,
            )
            outcome = clients.process_payment(
                existing, data["payment_method"], data["simulate"]
            )
            return settle(existing.id, *outcome), False

    info = clients.fetch_ticket_type(
        data["event_id"], data["ticket_type_id"], auth_header
    )

    try:
        order = reserve(
            user,
            data["event_id"],
            data["ticket_type_id"],
            data["quantity"],
            info,
            key,
        )
    except IntegrityError:
        existing = Order.objects.filter(
            attendee_id=user.id, idempotency_key=key
        ).first()
        if not existing:
            raise
        if existing.status != Order.Status.PENDING:
            return existing, False
        order = existing

    outcome = clients.process_payment(
        order, data["payment_method"], data["simulate"]
    )
    return settle(order.id, *outcome), True


def check_in(qr_token, staff_id, scan_id, event_id=None):
    """Atomically mark a ticket used. Repeating the same scan_id is safe."""
    from django.utils import timezone

    with transaction.atomic():
        ticket = Ticket.objects.select_for_update().filter(qr_token=qr_token).first()
        if not ticket:
            raise ApiError("invalid_ticket", "Ticket not recognised.", 404)

        inventory = ticket.order.inventory
        if event_id and inventory.event_id != event_id:
            raise ApiError("wrong_event", "Ticket is for a different event.", 409)

        if ticket.status == Ticket.Status.USED:
            if ticket.used_scan_id != scan_id:
                raise ApiError(
                    "already_used",
                    "Ticket has already been used.",
                    409,
                    {"used_at": ticket.used_at.isoformat()},
                )
        else:
            ticket.status = Ticket.Status.USED
            ticket.used_at = timezone.now()
            ticket.used_by = staff_id
            ticket.used_scan_id = scan_id
            ticket.save(
                update_fields=["status", "used_at", "used_by", "used_scan_id"]
            )

        return ticket, inventory
