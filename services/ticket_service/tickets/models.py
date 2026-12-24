import secrets
import uuid

from django.db import models
from django.db.models import F, Q


class TicketInventory(models.Model):
    """Stock counter for one ticket type. Ticket Service is the only writer."""

    ticket_type_id = models.UUIDField(primary_key=True)
    event_id = models.UUIDField(db_index=True)
    organizer_id = models.CharField(max_length=64, blank=True)
    event_title = models.CharField(max_length=255, blank=True)
    name = models.CharField(max_length=100)
    total = models.PositiveIntegerField()
    held = models.PositiveIntegerField(default=0)  # sold + reserved awaiting payment

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(held__gte=0), name="held_not_negative")]

    @property
    def remaining(self):
        return max(self.total - self.held, 0)


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending"
        PAID = "paid"
        FAILED = "failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    attendee_id = models.CharField(max_length=64, db_index=True)
    attendee_email = models.EmailField(blank=True)
    inventory = models.ForeignKey(TicketInventory, on_delete=models.PROTECT, related_name="orders")
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    total_amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    payment_reference = models.CharField(max_length=40, blank=True)
    failure_reason = models.CharField(max_length=255, blank=True)
    idempotency_key = models.CharField(max_length=64, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["attendee_id", "idempotency_key"], name="one_order_per_key")
        ]


def new_qr_token():
    return secrets.token_urlsafe(32)


class Ticket(models.Model):
    class Status(models.TextChoices):
        VALID = "valid"
        USED = "used"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="tickets")
    qr_token = models.CharField(max_length=64, unique=True, default=new_qr_token, editable=False)
    status = models.CharField(max_length=5, choices=Status.choices, default=Status.VALID)
    used_at = models.DateTimeField(null=True, blank=True)
    used_by = models.CharField(max_length=64, blank=True)
    used_scan_id = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
