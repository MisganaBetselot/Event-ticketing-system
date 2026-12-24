"""Purchase flow: reserve stock (txn), pay (no lock held), confirm or release (txn)."""
from django.db import IntegrityError, transaction

from common.api import ApiError

from . import clients
from .models import Order, Ticket, TicketInventory


def sync_inventory(event_id, ticket_type_id, info):
    """Create or refresh the counter. Must run inside a transaction; returns the locked row."""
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
    with transaction.atomic():
        inventory = sync_inventory(event_id, ticket_type_id, info)
        if quantity > inventory.remaining:
            raise ApiError(
                "sold_out", "Not enough tickets available.", 409, {"remaining": inventory.remaining}
            )
        inventory.held += quantity
        inventory.save(update_fields=["held"])
        return Order.objects.create(
            attendee_id=user.id, attendee_email=user.email, inventory=inventory,
            quantity=quantity, unit_price=info["price"],
            total_amount=info["price"] * quantity, idempotency_key=key,
        )


def settle(order_id, outcome, reference="", reason=""):
    """Move a pending order to paid or failed exactly once."""
    with transaction.atomic():
        order = Order.objects.select_for_update().get(id=order_id)
        if order.status != Order.Status.PENDING or outcome == "unknown":
            return order
        order.payment_reference = reference
        if outcome == "success":
            order.status = Order.Status.PAID
            Ticket.objects.bulk_create(Ticket(order=order) for _ in range(order.quantity))
            transaction.on_commit(
                lambda: clients.notify_purchase(order, order.tickets.values_list("id", flat=True))
            )
        else:
            order.status = Order.Status.FAILED
            order.failure_reason = reason or "Payment was not completed."
            inventory = TicketInventory.objects.select_for_update().get(pk=order.inventory_id)
            inventory.held -= order.quantity
            inventory.save(update_fields=["held"])
        order.save()
    return order


def purchase(user, data, auth_header, key):
    """Returns (order, created)."""
    if key:
        existing = Order.objects.filter(attendee_id=user.id, idempotency_key=key).first()
        if existing:
            return existing, False
    info = clients.fetch_ticket_type(data["event_id"], data["ticket_type_id"], auth_header)
    try:
        order = reserve(user, data["event_id"], data["ticket_type_id"], data["quantity"], info, key)
    except IntegrityError:
        existing = Order.objects.filter(attendee_id=user.id, idempotency_key=key).first()
        if not existing:
            raise
        return existing, False
    outcome = clients.process_payment(order, data["payment_method"], data["simulate"])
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
                    "already_used", "Ticket has already been used.", 409,
                    {"used_at": ticket.used_at.isoformat()},
                )
        else:
            ticket.status = Ticket.Status.USED
            ticket.used_at = timezone.now()
            ticket.used_by = staff_id
            ticket.used_scan_id = scan_id
            ticket.save(update_fields=["status", "used_at", "used_by", "used_scan_id"])
        return ticket, inventory
