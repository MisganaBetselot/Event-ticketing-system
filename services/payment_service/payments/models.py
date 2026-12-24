import secrets
import uuid

from django.db import models
from django.utils import timezone


def new_reference():
    return f"MOCK-{timezone.now():%Y%m%d}-{secrets.token_hex(6).upper()}"


class Payment(models.Model):
    """Sandbox only: no card numbers or real money are ever handled."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order_id = models.UUIDField(unique=True)  # one charge per order
    reference = models.CharField(max_length=40, unique=True, default=new_reference, editable=False)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3)
    payment_method = models.CharField(max_length=20)
    status = models.CharField(max_length=7)  # success | failed
    failure_reason = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
