
import hashlib

import requests
from django.conf import settings
from django.db import IntegrityError, transaction
from drf_spectacular.utils import (
    OpenApiResponse,
    extend_schema,
    inline_serializer,
)
from rest_framework import serializers
from rest_framework.views import APIView

from common.api import fail, ok
from common.auth import HasRole

from .models import CheckIn


class ScanSerializer(serializers.Serializer):
    qr_token = serializers.CharField(max_length=64)
    event_id = serializers.UUIDField(required=False)


ScanSuccessResponse = inline_serializer(
    name="ScanSuccessResponse",
    fields={
        "success": serializers.BooleanField(),
        "data": inline_serializer(
            name="ScanResult",
            fields={
                "ticket_id": serializers.UUIDField(),
                "event_id": serializers.UUIDField(),
                "event_title": serializers.CharField(),
                "ticket_type": serializers.CharField(),
                "checked_in_at": serializers.DateTimeField(),
                "check_in_id": serializers.UUIDField(),
                "gate_staff_id": serializers.CharField(),
            },
        ),
    },
)

ScanErrorResponse = inline_serializer(
    name="ScanErrorResponse",
    fields={
        "success": serializers.BooleanField(),
        "error": inline_serializer(
            name="ScanError",
            fields={
                "code": serializers.CharField(),
                "message": serializers.CharField(),
                "details": serializers.JSONField(allow_null=True),
            },
        ),
    },
)


def start_attempt(token_hash, staff_id):
    """Reuse the scan id of an unanswered attempt so a retry is not reported as a duplicate."""
    previous = CheckIn.objects.filter(
        token_hash=token_hash,
        gate_staff_id=staff_id,
        result=CheckIn.Result.UNCONFIRMED,
    ).first()

    if previous:
        claimed = CheckIn.objects.filter(
            pk=previous.pk,
            result=CheckIn.Result.UNCONFIRMED,
        ).update(result=CheckIn.Result.PENDING)

        if claimed:
            previous.result = CheckIn.Result.PENDING
            return previous

    return CheckIn.objects.create(
        token_hash=token_hash,
        gate_staff_id=staff_id,
    )


class ScanView(APIView):
    permission_classes = [HasRole("gate_staff", "admin")]

    @extend_schema(
        tags=["Check-in"],
        summary="Scan and validate a QR ticket",
        description=(
            "Accepts a QR token from gate staff, requests validation "
            "from Ticket Service, and records the check-in result. "
            "Only gate staff and administrators may use this endpoint."
        ),
        request=ScanSerializer,
        responses={
            200: ScanSuccessResponse,
            400: OpenApiResponse(
                response=ScanErrorResponse,
                description="Invalid scan request.",
            ),
            403: OpenApiResponse(
                response=ScanErrorResponse,
                description="User is not authorized to scan tickets.",
            ),
            404: OpenApiResponse(
                response=ScanErrorResponse,
                description="Ticket was not found.",
            ),
            409: OpenApiResponse(
                response=ScanErrorResponse,
                description="Ticket has already been used.",
            ),
            503: OpenApiResponse(
                response=ScanErrorResponse,
                description="Ticket Service is unavailable.",
            ),
        },
    )
    def post(self, request):
        serializer = ScanSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        token = serializer.validated_data["qr_token"]
        event_id = serializer.validated_data.get("event_id")

        attempt = start_attempt(
            hashlib.sha256(token.encode()).hexdigest(),
            request.user.id,
        )

        payload = {
            "qr_token": token,
            "staff_id": request.user.id,
            "scan_id": str(attempt.id),
            "event_id": str(event_id) if event_id else None,
        }

        try:
            response = requests.post(
                f"{settings.TICKET_SERVICE_URL}/internal/tickets/check-in/",
                json=payload,
                headers={"X-Service-Token": settings.SERVICE_TOKEN},
                timeout=settings.HTTP_TIMEOUT,
            )

            body = response.json()

            if response.status_code == 200:
                data = body["data"]
            elif response.status_code in (404, 409):
                return self.reject(
                    attempt,
                    body["error"],
                    response.status_code,
                )
            else:
                raise ValueError("unexpected status")

        except (
            requests.RequestException,
            ValueError,
            KeyError,
            TypeError,
        ):
            attempt.result = CheckIn.Result.UNCONFIRMED
            attempt.save(update_fields=["result"])

            return fail(
                "ticket_service_unavailable",
                "Could not verify the ticket. Scan again.",
                503,
            )

        attempt.result = CheckIn.Result.ACCEPTED
        attempt.ticket_id = data["ticket_id"]
        attempt.event_id = data["event_id"]
        attempt.checked_in_at = data["checked_in_at"]

        try:
            with transaction.atomic():
                attempt.save()
        except IntegrityError:
            attempt.ticket_id = None
            attempt.checked_in_at = None

            return self.reject(
                attempt,
                {
                    "code": "already_used",
                    "message": "Ticket has already been used.",
                },
                409,
            )

        return ok({
            **data,
            "check_in_id": str(attempt.id),
            "gate_staff_id": request.user.id,
        })

    def reject(self, attempt, error, status):
        attempt.result = CheckIn.Result.REJECTED
        attempt.reason = str(error.get("code", ""))[:40]
        attempt.save()

        return fail(
            error.get("code"),
            error.get("message"),
            status,
            error.get("details"),
        )
