from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import generics
from rest_framework.exceptions import PermissionDenied

from .models import Event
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
