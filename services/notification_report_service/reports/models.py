import uuid

from django.db import models


class Notification(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order_id = models.UUIDField(unique=True)  # never confirm the same order twice
    recipient_id = models.CharField(max_length=64)
    email = models.EmailField(blank=True)
    message = models.TextField()
    status = models.CharField(max_length=10)  # sent | simulated | failed
    created_at = models.DateTimeField(auto_now_add=True)
