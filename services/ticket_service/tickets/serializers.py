import base64
from io import BytesIO

import qrcode
from rest_framework import serializers

from .models import Order, Ticket


class PurchaseSerializer(serializers.Serializer):
    event_id = serializers.UUIDField()
    ticket_type_id = serializers.UUIDField()
    quantity = serializers.IntegerField(min_value=1, max_value=10)
    payment_method = serializers.ChoiceField(choices=["mock_card", "mock_mobile"], default="mock_card")
    simulate = serializers.ChoiceField(choices=["success", "failure"], default="success")


class CheckInSerializer(serializers.Serializer):
    qr_token = serializers.CharField(max_length=64)
    staff_id = serializers.CharField(max_length=64)
    scan_id = serializers.UUIDField()
    event_id = serializers.UUIDField(required=False, allow_null=True)


def qr_data_uri(token):
    buffer = BytesIO()
    qrcode.make(token).save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


class TicketSerializer(serializers.ModelSerializer):
    order_id = serializers.UUIDField(read_only=True)
    event_id = serializers.UUIDField(source="order.inventory.event_id", read_only=True)
    event_title = serializers.CharField(source="order.inventory.event_title", read_only=True)
    ticket_type = serializers.CharField(source="order.inventory.name", read_only=True)
    qr_code = serializers.SerializerMethodField()

    class Meta:
        model = Ticket
        fields = ["id", "order_id", "event_id", "event_title", "ticket_type", "status",
                  "qr_token", "qr_code", "used_at", "created_at"]

    def get_qr_code(self, ticket):
        return qr_data_uri(ticket.qr_token)


class OrderSerializer(serializers.ModelSerializer):
    event_id = serializers.UUIDField(source="inventory.event_id", read_only=True)
    ticket_type_id = serializers.UUIDField(source="inventory.ticket_type_id", read_only=True)
    tickets = TicketSerializer(many=True, read_only=True)

    class Meta:
        model = Order
        fields = ["id", "status", "event_id", "ticket_type_id", "quantity", "unit_price",
                  "total_amount", "payment_reference", "failure_reason", "tickets", "created_at"]
