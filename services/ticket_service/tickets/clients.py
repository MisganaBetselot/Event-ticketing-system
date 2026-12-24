"""REST calls to other services. The Event Service response shape lives ONLY in fetch_ticket_type."""
import logging
import uuid
from decimal import Decimal, InvalidOperation

import requests
from django.conf import settings

from common.api import ApiError

log = logging.getLogger(__name__)


def _headers():
    return {"X-Service-Token": settings.SERVICE_TOKEN}


def fetch_event(event_id, auth_header=None):
    url = f"{settings.EVENT_SERVICE_URL}/api/events/{event_id}/"
    headers = {"Authorization": auth_header} if auth_header else {}
    try:
        response = requests.get(url, headers=headers, timeout=settings.HTTP_TIMEOUT)
    except requests.RequestException:
        raise ApiError("event_service_unavailable", "Event Service is unreachable.", 503)
    if response.status_code == 404:
        raise ApiError("event_not_found", "Event not found.", 404)
    if response.status_code != 200:
        raise ApiError("event_service_error", "Event Service returned an error.", 502)
    try:
        body = response.json()
        return body.get("data", body)
    except (ValueError, AttributeError):
        raise ApiError("event_service_error", "Event Service returned invalid data.", 502)


def fetch_ticket_type(event_id, ticket_type_id, auth_header=None):
    """Expected: {title, status, organizer_id, ticket_types: [{id, name, price, quantity}]}."""
    event = fetch_event(event_id, auth_header)
    status = str(event.get("status", "published")).lower()
    if status != "published":
        raise ApiError("event_not_on_sale", "This event is not on sale.", 409)
    for item in event.get("ticket_types") or []:
        if str(item.get("id")) != str(ticket_type_id):
            continue
        quantity = item.get("quantity", item.get("available_quantity"))
        try:
            price = Decimal(str(item["price"])).quantize(Decimal("0.01"))
            quantity = int(quantity)
            if price < 0 or quantity < 0:
                raise ValueError
        except (KeyError, TypeError, ValueError, InvalidOperation):
            raise ApiError("event_service_error", "Ticket type has an invalid price or quantity.", 502)
        return {
            "name": str(item.get("name", "Ticket"))[:100],
            "price": price,
            "quantity": quantity,
            "event_title": str(event.get("title", ""))[:255],
            "organizer_id": str(event.get("organizer_id") or ""),
        }
    raise ApiError("ticket_type_not_found", "Ticket type not found for this event.", 404)


def process_payment(order, payment_method, simulate):
    """Returns ("success"|"failed"|"unknown", reference, reason)."""
    payload = {
        "order_id": str(order.id),
        "amount": str(order.total_amount),
        "currency": settings.CURRENCY,
        "payment_method": payment_method,
        "simulate": simulate,
    }
    try:
        response = requests.post(
            f"{settings.PAYMENT_SERVICE_URL}/api/payments/process/",
            json=payload, headers=_headers(), timeout=settings.HTTP_TIMEOUT,
        )
        data = response.json().get("data") or {}
    except (requests.RequestException, ValueError, AttributeError):
        return "unknown", "", ""
    return read_payment(data)


def read_payment(data):
    if data.get("status") in ("success", "failed"):
        return data["status"], data.get("reference", ""), data.get("failure_reason", "")
    return "unknown", "", ""


def lookup_payment(order_id):
    """Like process_payment, but read-only. "missing" means no charge exists."""
    try:
        response = requests.get(
            f"{settings.PAYMENT_SERVICE_URL}/internal/payments/by-order/{uuid.UUID(str(order_id))}/",
            headers=_headers(), timeout=settings.HTTP_TIMEOUT,
        )
        if response.status_code == 404 and response.json()["error"]["code"] == "payment_not_found":
            return "missing", "", ""
        return read_payment(response.json().get("data") or {})
    except (requests.RequestException, ValueError, AttributeError, KeyError, TypeError):
        return "unknown", "", ""


def notify_purchase(order, ticket_ids):
    """Best effort: a notification failure must never undo a paid order."""
    payload = {
        "order_id": str(order.id),
        "recipient_id": order.attendee_id,
        "email": order.attendee_email,
        "event_title": order.inventory.event_title,
        "ticket_ids": [str(i) for i in ticket_ids],
        "total_amount": str(order.total_amount),
    }
    try:
        requests.post(
            f"{settings.NOTIFICATION_SERVICE_URL}/internal/notifications/purchase/",
            json=payload, headers=_headers(), timeout=settings.HTTP_TIMEOUT,
        ).raise_for_status()
    except requests.RequestException:
        log.warning("Purchase notification failed for order %s", order.id)

def _event_reservation_request(action, event_id, reservation_id, payload=None):
    try:
        response = requests.post(
            f"{settings.EVENT_SERVICE_URL}/internal/events/{event_id}/{action}/",
            json=payload or {"reservation_id": str(reservation_id)},
            headers=_headers(),
            timeout=settings.HTTP_TIMEOUT,
        )
    except requests.RequestException:
        raise ApiError("event_service_unavailable", "Event Service is unreachable.", 503)

    try:
        body = response.json()
    except ValueError:
        raise ApiError("event_service_error", "Event Service returned invalid data.", 502)

    if not response.ok or not body.get("success"):
        error = body.get("error") or {}
        raise ApiError(
            error.get("code", "event_service_error"),
            error.get("message", "Event Service rejected the request."),
            response.status_code if response.status_code >= 400 else 502,
        )

    return body.get("data") or {}


def reserve_event_tickets(event_id, ticket_type_id, reservation_id, quantity):
    return _event_reservation_request(
        "reserve", event_id, reservation_id,
        {
            "ticket_type_id": str(ticket_type_id),
            "reservation_id": str(reservation_id),
            "quantity": quantity,
            "expires_in_seconds": 600,
        },
    )


def confirm_event_reservation(event_id, reservation_id):
    return _event_reservation_request("confirm", event_id, reservation_id)


def release_event_reservation(event_id, reservation_id):
    return _event_reservation_request("release", event_id, reservation_id)        
