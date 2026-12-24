from django.urls import path

from . import views

urlpatterns = [
    path("api/payments/process/", views.ProcessPaymentView.as_view()),
    path("internal/payments/by-order/<uuid:order_id>/", views.PaymentByOrderView.as_view()),
]
