from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone
from django.shortcuts import get_object_or_404
from rest_framework import generics
from rest_framework.exceptions import PermissionDenied, ValidationError

from .models import Event, Reservation, TicketType
from .permissions import EventPermission, can_manage, role_of
from .serializers import EventSerializer, TicketTypeSerializer


def visible_events(request):
    events = Event.objects.prefetch_related('ticket_types')
    if role_of(request) == 'admin':
        return events
    allowed = Q(status='published')
    if role_of(request) == 'organizer':
        # organizers can also see their own drafts
        allowed = allowed | Q(organizer_id=request.user.id)
    return events.filter(allowed)


class EventListView(generics.ListCreateAPIView):
    serializer_class = EventSerializer
    permission_classes = [EventPermission]

    def get_queryset(self):
        # ?mine=1 is for the organizer dashboard
        if self.request.query_params.get('mine') and self.request.auth:
            return Event.objects.filter(organizer_id=self.request.user.id)
        return Event.objects.filter(status='published')

    def perform_create(self, serializer):
        serializer.save(organizer_id=self.request.user.id)


class EventDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = EventSerializer
    permission_classes = [EventPermission]

    def get_queryset(self):
        return visible_events(self.request)

    def perform_destroy(self, event):
        # we don't really delete, people may already have tickets
        event.status = Event.Status.CANCELLED
        event.save()


class TicketTypeCreateView(generics.CreateAPIView):
    serializer_class = TicketTypeSerializer
    permission_classes = [EventPermission]

    def perform_create(self, serializer):
        event = get_object_or_404(Event, pk=self.kwargs['pk'])
        if not can_manage(self.request, event):
            raise PermissionDenied('This is not your event.')
        serializer.save(event=event)


def seats_taken(ticket_type):
    held = Reservation.objects.filter(
        ticket_type=ticket_type,
        status=Reservation.Status.RESERVED,
        expires_at__gt=timezone.now()
    ).aggregate(total=Sum('quantity'))['total'] or 0
    return ticket_type.sold_quantity + held


class TicketTypeDetailView(generics.UpdateAPIView, generics.DestroyAPIView):
    queryset = TicketType.objects.all()
    serializer_class = TicketTypeSerializer
    permission_classes = [EventPermission]

    def get_object(self):
        # locked, so nobody can reserve while we change the numbers
        ticket_type = get_object_or_404(
            TicketType.objects.select_for_update(),
            pk=self.kwargs['type_pk'], event_id=self.kwargs['pk'])
        if not can_manage(self.request, ticket_type.event):
            raise PermissionDenied('This is not your event.')
        return ticket_type

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        return super().update(request, *args, **kwargs)

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        return super().destroy(request, *args, **kwargs)

    def perform_update(self, serializer):
        quantity = serializer.validated_data.get('available_quantity')
        if quantity is not None and quantity < seats_taken(serializer.instance):
            raise ValidationError(
                {'available_quantity': 'Cannot be below tickets sold or reserved.'})
        serializer.save()

    def perform_destroy(self, ticket_type):
        if seats_taken(ticket_type):
            raise ValidationError('This ticket type has sales or reservations.')
        ticket_type.delete()
