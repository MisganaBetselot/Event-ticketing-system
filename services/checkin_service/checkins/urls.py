from django.urls import path

from . import views

urlpatterns = [path("api/checkin/scan/", views.ScanView.as_view())]
