from django.urls import path

from . import views

urlpatterns = [
    path('', views.EventListView.as_view()),
    path('<uuid:pk>/', views.EventDetailView.as_view()),
    path('<uuid:pk>/ticket-types/', views.TicketTypeCreateView.as_view()),
]
