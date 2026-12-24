import uuid
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from events.models import Event


class Command(BaseCommand):
    help = 'Adds one sample event for the demo'

    def handle(self, *args, **options):
        start = timezone.now() + timedelta(days=30)
        event, created = Event.objects.get_or_create(
            title='Addis Tech Meetup',
            defaults={
                'description': 'Sample event for our demo',
                'location': 'Addis Ababa',
                'start_date': start,
                'end_date': start + timedelta(hours=3),
                'organizer_id': uuid.uuid4(),
                'status': 'published',
            },
        )
        if created:
            event.ticket_types.create(name='Regular', price=200, available_quantity=100)
            event.ticket_types.create(name='VIP', price=500, available_quantity=20)
        self.stdout.write('Sample event ready')
