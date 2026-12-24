from django.utils import timezone
from rest_framework import serializers

from .models import Event, TicketType


class TicketTypeSerializer(serializers.ModelSerializer):
    price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0)

    class Meta:
        model = TicketType
        fields = ['id', 'event', 'name', 'price', 'available_quantity']
        read_only_fields = ['event']


class EventSerializer(serializers.ModelSerializer):
    ticket_types = TicketTypeSerializer(many=True, read_only=True)

    class Meta:
        model = Event
        fields = ['id', 'title', 'description', 'location', 'start_date',
                  'end_date', 'organizer_id', 'status', 'ticket_types']
        read_only_fields = ['organizer_id']

    def validate(self, data):
        # on PATCH only some fields come, so take the rest from the saved event
        start = data.get('start_date', getattr(self.instance, 'start_date', None))
        end = data.get('end_date', getattr(self.instance, 'end_date', None))
        if end <= start:
            raise serializers.ValidationError({'end_date': 'End must be after start.'})
        if 'start_date' in data and start < timezone.now():
            raise serializers.ValidationError({'start_date': 'Start cannot be in the past.'})
        return data
