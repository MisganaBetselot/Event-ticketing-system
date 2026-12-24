import uuid

from django.db import models
from django.db.models import Q


class CheckIn(models.Model):
    """One row per scan attempt: the audit log and the attendance record."""

    class Result(models.TextChoices):
        PENDING = "pending"
        ACCEPTED = "accepted"
        REJECTED = "rejected"
        UNCONFIRMED = "unconfirmed"  # no answer from Ticket Service

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)  # scan id
    token_hash = models.CharField(max_length=64, db_index=True)  # raw QR tokens are not stored
    ticket_id = models.UUIDField(null=True, blank=True)
    event_id = models.UUIDField(null=True, blank=True)
    gate_staff_id = models.CharField(max_length=64)
    result = models.CharField(max_length=11, choices=Result.choices, default=Result.PENDING)
    reason = models.CharField(max_length=40, blank=True)
    scanned_at = models.DateTimeField(auto_now_add=True)
    checked_in_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["ticket_id"], condition=Q(result="accepted"), name="one_accepted_scan_per_ticket"
        )]
