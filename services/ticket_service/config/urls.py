
from django.http import JsonResponse
from django.urls import include, path

from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularSwaggerView,
)


urlpatterns = [
    path(
        "health/",
        lambda request: JsonResponse({
            "success": True,
            "data": {"status": "ok"}
        }),
    ),

    path("", include("tickets.urls")),

    # OpenAPI schema and Swagger documentation
    path(
        "api/schema/",
        SpectacularAPIView.as_view(),
        name="schema",
    ),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="schema"),
        name="swagger-ui",
    ),
]
