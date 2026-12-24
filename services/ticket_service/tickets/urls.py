from django.urls import path

from . import views

urlpatterns = [
    path("api/tickets/purchase/", views.PurchaseView.as_view()),
    path("api/tickets/my/", views.MyTicketsView.as_view()),
    path("api/tickets/<uuid:ticket_id>/", views.TicketDetailView.as_view()),
    # Service-to-service only: do not route /internal/ through the gateway.
    path("internal/tickets/check-in/", views.CheckInView.as_view()),
    path("internal/tickets/stats/", views.StatsView.as_view()),
]
