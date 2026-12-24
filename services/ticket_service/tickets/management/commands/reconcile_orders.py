"""Resolve orders left pending because the payment outcome was never received."""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from common.api import ApiError
from tickets import clients, services
from tickets.models import Order


class Command(BaseCommand):
    help = "Settle stale pending orders by asking the Payment Service what happened."

    def add_arguments(self, parser):
        parser.add_argument("--minutes", type=int, default=5)

    def handle(self, *args, minutes, **options):
        cutoff = timezone.now() - timedelta(minutes=minutes)
        for order in Order.objects.filter(status=Order.Status.PENDING, created_at__lte=cutoff):
            outcome, reference, reason = clients.lookup_payment(order.id)
            if outcome == "missing":
                outcome, reason = "failed", "Payment was never processed."
            try:
                order = services.settle(order.id, outcome, reference, reason)
            except ApiError as error:
                # one bad order must not stop the rest
                self.stderr.write(f"{order.id}: {error.message}")
                continue
            self.stdout.write(f"{order.id}: {order.status}")
