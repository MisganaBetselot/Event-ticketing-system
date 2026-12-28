
from django.urls import path

from . import views

urlpatterns = [
    path("api/reports/summary/", views.SummaryView.as_view()),
    path("api/reports/export/pdf/", views.PDFExportView.as_view()),
    path("api/reports/export/excel/", views.ExcelExportView.as_view()),
    path(
        "internal/notifications/purchase/",
        views.PurchaseNotificationView.as_view(),
    ),
]
