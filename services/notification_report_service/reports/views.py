
import logging
from decimal import Decimal
from io import BytesIO

import requests
from django.conf import settings
from django.core.mail import send_mail
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import serializers
from rest_framework.views import APIView

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

from drf_spectacular.utils import (
    extend_schema,
    inline_serializer,
    OpenApiParameter,
    OpenApiExample,
)
from drf_spectacular.types import OpenApiTypes

from common.api import ApiError, ok
from common.auth import HasRole, IsService

from .models import Notification

log = logging.getLogger(__name__)


class PurchaseNoticeSerializer(serializers.Serializer):
    order_id = serializers.UUIDField()
    recipient_id = serializers.CharField(max_length=64)
    email = serializers.EmailField(required=False, allow_blank=True, default="")
    event_title = serializers.CharField(
        required=False,
        allow_blank=True,
        default="your event",
    )
    ticket_ids = serializers.ListField(
        child=serializers.UUIDField(),
        allow_empty=False,
    )
    total_amount = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
    )


class PurchaseNotificationView(APIView):
    authentication_classes = []
    permission_classes = [IsService]

    @extend_schema(
        tags=["Notifications"],
        summary="Send purchase confirmation notification",
        description=(
            "Receives purchase information from another backend service "
            "and creates a purchase confirmation notification. "
            "Requires the X-Service-Token header."
        ),
        request=PurchaseNoticeSerializer,
        parameters=[
            OpenApiParameter(
                name="X-Service-Token",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.HEADER,
                required=True,
                description="Shared service authentication token.",
            ),
        ],
        responses={
            201: inline_serializer(
                name="PurchaseNotificationCreatedResponse",
                fields={
                    "success": serializers.BooleanField(),
                    "data": inline_serializer(
                        name="PurchaseNotificationCreatedData",
                        fields={
                            "id": serializers.UUIDField(),
                            "status": serializers.CharField(),
                        },
                    ),
                },
            ),
            200: inline_serializer(
                name="PurchaseNotificationExistingResponse",
                fields={
                    "success": serializers.BooleanField(),
                    "data": inline_serializer(
                        name="PurchaseNotificationExistingData",
                        fields={
                            "id": serializers.UUIDField(),
                            "status": serializers.CharField(),
                        },
                    ),
                },
            ),
            400: OpenApiTypes.OBJECT,
            403: OpenApiTypes.OBJECT,
        },
        examples=[
            OpenApiExample(
                "Purchase notification request",
                value={
                    "order_id": "11111111-1111-4111-8111-111111111111",
                    "recipient_id": "user-123",
                    "email": "attendee@example.com",
                    "event_title": "Software Engineering Conference",
                    "ticket_ids": [
                        "22222222-2222-4222-8222-222222222222"
                    ],
                    "total_amount": "500.00",
                },
                request_only=True,
            ),
        ],
    )
    def post(self, request):
        serializer = PurchaseNoticeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        message = (
            f"Your purchase of {len(data['ticket_ids'])} ticket(s) for "
            f"{data['event_title'] or 'your event'} is confirmed. "
            f"Total: {data['total_amount']:.2f}. "
            f"Order: {data['order_id']}."
        )

        notice, created = Notification.objects.get_or_create(
            order_id=data["order_id"],
            defaults={
                "recipient_id": data["recipient_id"],
                "email": data["email"],
                "message": message,
                "status": "simulated",
            },
        )

        if created and notice.email:
            try:
                send_mail(
                    "Ticket purchase confirmation",
                    message,
                    None,
                    [notice.email],
                )

                if not settings.EMAIL_BACKEND.endswith(
                    "console.EmailBackend"
                ):
                    notice.status = "sent"

            except Exception:
                log.exception(
                    "Email failed for order %s",
                    notice.order_id,
                )
                notice.status = "failed"

            notice.save(update_fields=["status"])

        return ok(
            {
                "id": str(notice.id),
                "status": notice.status,
            },
            201 if created else 200,
        )


def summarize(rows):
    return {
        "tickets_sold": sum(r["tickets_sold"] for r in rows),
        "total_revenue": (
            f"{sum((Decimal(str(r['revenue'])) for r in rows), Decimal('0')):.2f}"
        ),
        "attendance": sum(r["attendance"] for r in rows),
        "remaining_quantity": sum(r["remaining"] for r in rows),
    }


def get_report_rows(request):
    params = {}

    event_id = request.query_params.get("event_id")

    if event_id:
        try:
            params["event_id"] = str(
                serializers.UUIDField().run_validation(event_id)
            )
        except serializers.ValidationError:
            raise ApiError(
                "invalid_event_id",
                "The event_id must be a valid UUID.",
                400,
            )

    if request.user.role == "organizer":
        params["organizer_id"] = request.user.id

    try:
        response = requests.get(
            f"{settings.TICKET_SERVICE_URL}/internal/tickets/stats/",
            params=params,
            headers={
                "X-Service-Token": settings.SERVICE_TOKEN
            },
            timeout=settings.HTTP_TIMEOUT * 2,
        )

        response.raise_for_status()
        rows = response.json()["data"]

        if not isinstance(rows, list):
            raise ValueError("Invalid ticket statistics response")

        return rows

    except (requests.RequestException, ValueError, KeyError):
        raise ApiError(
            "ticket_service_unavailable",
            "Ticket data is unavailable.",
            503,
        )


class SummaryView(APIView):
    """Admins see everything; organizers see only their own events."""

    permission_classes = [HasRole("admin", "organizer")]

    @extend_schema(
        tags=["Reports"],
        summary="Get sales and attendance summary",
        description=(
            "Returns ticket sales, total revenue, attendance, remaining "
            "ticket quantity, and breakdown by ticket type. "
            "Admins can see all events. Organizers see their own events."
        ),
        parameters=[
            OpenApiParameter(
                name="event_id",
                type=OpenApiTypes.UUID,
                location=OpenApiParameter.QUERY,
                required=False,
                description="Optional event ID to filter the report.",
            ),
        ],
        responses={
            200: inline_serializer(
                name="ReportSummaryResponse",
                fields={
                    "success": serializers.BooleanField(),
                    "data": inline_serializer(
                        name="ReportSummaryData",
                        fields={
                            "tickets_sold": serializers.IntegerField(),
                            "total_revenue": serializers.CharField(),
                            "attendance": serializers.IntegerField(),
                            "remaining_quantity": serializers.IntegerField(),
                            "by_ticket_type": serializers.ListField(
                                child=serializers.DictField()
                            ),
                        },
                    ),
                },
            ),
            400: OpenApiTypes.OBJECT,
            403: OpenApiTypes.OBJECT,
            503: OpenApiTypes.OBJECT,
        },
    )
    def get(self, request):
        rows = get_report_rows(request)

        return ok(
            {
                **summarize(rows),
                "by_ticket_type": rows,
            }
        )


def pdf_escape(value):
    """Escape text for a PDF literal string."""
    value = str(value).encode("latin-1", "replace").decode("latin-1")
    return (
        value.replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
    )


def create_pdf(lines):
    """Create a simple multi-page PDF without external PDF libraries."""
    page_lines = 48
    pages = [
        lines[i:i + page_lines]
        for i in range(0, len(lines), page_lines)
    ] or [[]]

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        None,
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>",
    ]

    page_ids = []

    for page_number, page_content in enumerate(pages, start=1):
        page_id = len(objects) + 1
        content_id = page_id + 1
        page_ids.append(page_id)

        commands = []

        for index, line in enumerate(page_content):
            y = 550 - index * 11
            font_size = 15 if index == 0 and page_number == 1 else 8

            font = "F1" if font_size == 15 else "F2"

            commands.append(
                f"BT /{font} {font_size} Tf 35 {y} Td "
                f"({pdf_escape(line)}) Tj ET"
            )

        commands.append(
            f"BT /F1 8 Tf 760 20 Td (Page {page_number}) Tj ET"
        )

        stream = "\n".join(commands).encode("latin-1")

        page_object = (
            f"<< /Type /Page /Parent 2 0 R "
            f"/MediaBox [0 0 842 595] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
            f"/Contents {content_id} 0 R >>"
        ).encode("ascii")

        content_object = (
            b"<< /Length "
            + str(len(stream)).encode("ascii")
            + b" >>\nstream\n"
            + stream
            + b"\nendstream"
        )

        objects.append(page_object)
        objects.append(content_object)

    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)

    objects[1] = (
        f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>"
    ).encode("ascii")

    output = BytesIO()
    output.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")

    offsets = [0]

    for number, obj in enumerate(objects, start=1):
        offsets.append(output.tell())
        output.write(f"{number} 0 obj\n".encode("ascii"))
        output.write(obj)
        output.write(b"\nendobj\n")

    xref_position = output.tell()

    output.write(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    output.write(b"0000000000 65535 f \n")

    for offset in offsets[1:]:
        output.write(f"{offset:010d} 00000 n \n".encode("ascii"))

    output.write(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_position}\n%%EOF"
        ).encode("ascii")
    )

    return output.getvalue()


class PDFExportView(APIView):
    permission_classes = [HasRole("admin", "organizer")]

    @extend_schema(
        tags=["Reports"],
        summary="Download sales and attendance report as PDF",
        parameters=[
            OpenApiParameter(
                name="event_id",
                type=OpenApiTypes.UUID,
                location=OpenApiParameter.QUERY,
                required=False,
            ),
        ],
        responses={200: OpenApiTypes.BINARY},
    )
    def get(self, request):
        rows = get_report_rows(request)
        totals = summarize(rows)

        generated = timezone.now().strftime("%Y-%m-%d %H:%M")

        lines = [
            "EVENT TICKETING SYSTEM",
            "Sales and Attendance Report",
            f"Generated: {generated}",
            "",
            f"Tickets sold: {totals['tickets_sold']}",
            f"Revenue: ETB {totals['total_revenue']}",
            f"Checked in: {totals['attendance']}",
            f"Remaining: {totals['remaining_quantity']}",
            "",
            "-" * 105,
            f"{'Event':28} {'Ticket Type':18} {'Sold':>7} "
            f"{'Revenue':>12} {'Checked In':>10} {'Remaining':>10}",
            "-" * 105,
        ]

        if not rows:
            lines.append("No report data available.")
        else:
            for row in rows:
                revenue = Decimal(str(row["revenue"]))

                lines.append(
                    f"{str(row['event_title'])[:28]:28} "
                    f"{str(row['ticket_type'])[:18]:18} "
                    f"{row['tickets_sold']:>7} "
                    f"{revenue:>12.2f} "
                    f"{row['attendance']:>10} "
                    f"{row['remaining']:>10}"
                )

        response = HttpResponse(
            create_pdf(lines),
            content_type="application/pdf",
        )
        response["Content-Disposition"] = (
            'attachment; filename="sales-attendance-report.pdf"'
        )

        return response


class ExcelExportView(APIView):
    permission_classes = [HasRole("admin", "organizer")]

    @extend_schema(
        tags=["Reports"],
        summary="Download sales and attendance report as Excel",
        parameters=[
            OpenApiParameter(
                name="event_id",
                type=OpenApiTypes.UUID,
                location=OpenApiParameter.QUERY,
                required=False,
            ),
        ],
        responses={200: OpenApiTypes.BINARY},
    )
    def get(self, request):
        rows = get_report_rows(request)
        totals = summarize(rows)

        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Sales Report"

        sheet.append(["Event Ticketing System"])
        sheet.append(["Sales and Attendance Report"])
        sheet.append([
            "Generated",
            timezone.now().strftime("%Y-%m-%d %H:%M"),
        ])
        sheet.append([])
        sheet.append(["Tickets Sold", totals["tickets_sold"]])
        sheet.append(["Revenue (ETB)", float(totals["total_revenue"])])
        sheet.append(["Checked In", totals["attendance"]])
        sheet.append(["Remaining", totals["remaining_quantity"]])
        sheet.append([])

        headers = [
            "Event",
            "Ticket Type",
            "Sold",
            "Revenue (ETB)",
            "Checked In",
            "Remaining",
        ]
        sheet.append(headers)

        for row in rows:
            sheet.append([
                str(row["event_title"]),
                str(row["ticket_type"]),
                row["tickets_sold"],
                float(Decimal(str(row["revenue"]))),
                row["attendance"],
                row["remaining"],
            ])

        for cell in sheet[10]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill(
                fill_type="solid",
                fgColor="243B53",
            )
            cell.alignment = Alignment(horizontal="center")

        for column, width in {
            "A": 35,
            "B": 25,
            "C": 14,
            "D": 18,
            "E": 16,
            "F": 16,
        }.items():
            sheet.column_dimensions[column].width = width

        sheet.freeze_panes = "A11"
        sheet.auto_filter.ref = f"A10:F{max(10, sheet.max_row)}"

        buffer = BytesIO()
        workbook.save(buffer)
        buffer.seek(0)

        response = HttpResponse(
            buffer.getvalue(),
            content_type=(
                "application/vnd.openxmlformats-officedocument."
                "spreadsheetml.sheet"
            ),
        )
        response["Content-Disposition"] = (
            'attachment; filename="sales-attendance-report.xlsx"'
        )

        return response
