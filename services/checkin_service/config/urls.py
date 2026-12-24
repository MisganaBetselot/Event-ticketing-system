from django.http import JsonResponse
from django.urls import include, path

urlpatterns = [
    path("health/", lambda request: JsonResponse({"success": True, "data": {"status": "ok"}})),
    path("", include("checkins.urls")),
]
