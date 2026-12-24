
from django.urls import path
from . import internal_views

urlpatterns = [
    path(
        '<uuid:event_id>/reserve/',
        internal_views.reserve_tickets,
    ),
    path(
        '<uuid:event_id>/release/',
        internal_views.release_tickets,
    ),
    path(
        '<uuid:event_id>/confirm/',
        internal_views.confirm_tickets,
    ),
]
