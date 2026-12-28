
"""End-to-end integration test for the Event Ticketing System.

Run from the repository root using:
    python services/ticket_service/check_services.py

All six Docker services must be running and accessible on ports 8001-8006.
"""

import json
import subprocess
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]

PORTS = {
    "User Service": 8001,
    "Event Service": 8002,
    "Ticket Service": 8003,
    "Payment Service": 8004,
    "Check-in Service": 8005,
    "Notification and Report Service": 8006,
}

NOTIFICATION_SERVICE = "notification-report-service"
USER_SERVICE = "user-service"

RUN_ID = uuid.uuid4().hex[:10]
PASSWORD = "Integration#" + uuid.uuid4().hex + "A9!"
BASE = "http://127.0.0.1"

passed = 0


def report(step, success, details=""):
    global passed

    if success:
        passed += 1
        print(f"PASS  {step}" + (f" - {details}" if details else ""))
    else:
        print(f"FAIL  {step}" + (f" - {details}" if details else ""))
        raise SystemExit(1)


def request(port, path, method="GET", body=None, token=None, extra_headers=None):
    headers = {"Accept": "application/json"}

    if body is not None:
        headers["Content-Type"] = "application/json"

    if token:
        headers["Authorization"] = "Bearer " + token

    if extra_headers:
        headers.update(extra_headers)

    data = None if body is None else json.dumps(body).encode("utf-8")

    req = urllib.request.Request(
        f"{BASE}:{port}{path}",
        data=data,
        headers=headers,
        method=method,
    )

    try:
        with urllib.request.urlopen(req, timeout=25) as response:
            raw = response.read().decode("utf-8")
            return response.status, json.loads(raw) if raw else {}

    except urllib.error.HTTPError as error:
        raw = error.read().decode("utf-8")

        try:
            parsed = json.loads(raw)
        except ValueError:
            parsed = {"raw": raw}

        return error.code, parsed

    except Exception as error:
        return 0, {"error": str(error)}


def data_of(response):
    if isinstance(response, dict) and "data" in response:
        return response["data"]

    return response


def docker_shell(service, code):
    """Run a Django shell command inside a Docker Compose service."""

    return subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            service,
            "python",
            "manage.py",
            "shell",
            "-c",
            code,
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )


def create_account(role):
    username = f"it_{role}_{RUN_ID}"

    body = {
        "username": username,
        "email": f"{username}@example.com",
        "password": PASSWORD,
        "role": role,
    }

    status, result = request(
        8001,
        "/api/users/register/",
        "POST",
        body,
    )

    report(f"Register {role}", status == 201, f"HTTP {status}")

    return username


def login(username):
    status, result = request(
        8001,
        "/api/users/login/",
        "POST",
        {
            "username": username,
            "password": PASSWORD,
        },
    )

    token = result.get("access") if isinstance(result, dict) else None

    report(
        f"Login {username}",
        status == 200 and bool(token),
        f"HTTP {status}",
    )

    return token


def create_gate_staff():
    username = f"it_gate_{RUN_ID}"
    email = f"{username}@example.com"

    code = (
        "from accounts.models import User; "
        f"User.objects.create_user(username='{username}', "
        f"email='{email}', password='{PASSWORD}', "
        "role='gate_staff'); "
        "print('GATE_STAFF_CREATED')"
    )

    result = docker_shell(USER_SERVICE, code)

    if result.returncode != 0 or "GATE_STAFF_CREATED" not in result.stdout:
        print(result.stdout)
        print(result.stderr)
        report("Create Gate Staff", False, "Docker user creation failed")

    report("Create Gate Staff", True)

    return username


def verify_notification(order_id):
    code = (
        "from reports.models import Notification; "
        f"n = Notification.objects.filter(order_id='{order_id}').first(); "
        "print('NOTIFICATION_RESULT=' + (n.status if n else ''))"
    )

    for attempt in range(5):
        result = docker_shell(NOTIFICATION_SERVICE, code)

        if result.returncode != 0:
            print(result.stdout)
            print(result.stderr)

            report(
                "Notification database verification",
                False,
                "Could not query Notification and Report Service database",
            )

        marker = "NOTIFICATION_RESULT="

        line = next(
            (
                line
                for line in result.stdout.splitlines()
                if marker in line
            ),
            None,
        )

        if line:
            status = line.split(marker, 1)[1].strip()

            if status:
                report(
                    "Notification database record",
                    status in ("simulated", "sent"),
                    f"status={status}",
                )
                return

        time.sleep(1)

    report(
        "Notification database record",
        False,
        "No notification record found for the purchased order",
    )


def main():
    print("\nEVENT TICKETING SYSTEM - INTEGRATION TEST")
    print("=" * 48)

    # 1. Check that all six services are reachable.
    for name, port in PORTS.items():
        status, _ = request(port, "/api/schema/")

        report(
            f"{name} reachable",
            status == 200,
            f"HTTP {status}",
        )

    # 2. Create and authenticate test users.
    organizer_name = create_account("organizer")
    attendee_name = create_account("attendee")

    organizer_token = login(organizer_name)
    attendee_token = login(attendee_name)

    staff_name = create_gate_staff()
    staff_token = login(staff_name)

    # 3. Create a future event.
    start = datetime.now(timezone.utc) + timedelta(days=30)
    end = start + timedelta(hours=2)

    event_body = {
        "title": f"Integration Test Event {RUN_ID}",
        "description": "Automatically created by the integration test.",
        "location": "Test Hall",
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
    }

    status, result = request(
        8002,
        "/api/events/",
        "POST",
        event_body,
        organizer_token,
    )

    event = data_of(result)
    event_id = event.get("id") if isinstance(event, dict) else None

    report(
        "Create event",
        status == 201 and bool(event_id),
        f"HTTP {status}",
    )

    # 4. Publish the event.
    status, result = request(
        8002,
        f"/api/events/{event_id}/",
        "PATCH",
        {"status": "published"},
        organizer_token,
    )

    report("Publish event", status == 200, f"HTTP {status}")

    # 5. Create ticket type.
    status, result = request(
        8002,
        f"/api/events/{event_id}/ticket-types/",
        "POST",
        {
            "name": "Integration Regular",
            "price": "100.00",
            "available_quantity": 2,
        },
        organizer_token,
    )

    ticket_type = data_of(result)

    ticket_type_id = (
        ticket_type.get("id")
        if isinstance(ticket_type, dict)
        else None
    )

    report(
        "Create ticket type",
        status == 201 and bool(ticket_type_id),
        f"HTTP {status}",
    )

    # 6. Test failed payment.
    status, result = request(
        8003,
        "/api/tickets/purchase/",
        "POST",
        {
            "event_id": event_id,
            "ticket_type_id": ticket_type_id,
            "quantity": 1,
            "payment_method": "mock_card",
            "simulate": "failure",
        },
        attendee_token,
        {"Idempotency-Key": f"it-fail-{RUN_ID}"},
    )

    report("Declined payment", status == 402, f"HTTP {status}")

    # 7. Test successful purchase.
    status, result = request(
        8003,
        "/api/tickets/purchase/",
        "POST",
        {
            "event_id": event_id,
            "ticket_type_id": ticket_type_id,
            "quantity": 2,
            "payment_method": "mock_card",
            "simulate": "success",
        },
        attendee_token,
        {"Idempotency-Key": f"it-success-{RUN_ID}"},
    )

    order = data_of(result)

    order_id = order.get("id") if isinstance(order, dict) else None

    tickets = (
        order.get("tickets", [])
        if isinstance(order, dict)
        else []
    )

    report(
        "Successful purchase",
        status == 201 and bool(order_id) and len(tickets) == 2,
        f"HTTP {status}; tickets={len(tickets)}",
    )

    report(
        "Tickets issued as valid",
        all(ticket.get("status") == "valid" for ticket in tickets),
    )

    # 8. Test sold-out purchase.
    status, result = request(
        8003,
        "/api/tickets/purchase/",
        "POST",
        {
            "event_id": event_id,
            "ticket_type_id": ticket_type_id,
            "quantity": 1,
            "payment_method": "mock_card",
            "simulate": "success",
        },
        attendee_token,
        {"Idempotency-Key": f"it-extra-{RUN_ID}"},
    )

    report(
        "Sold-out purchase rejected",
        status == 409,
        f"HTTP {status}",
    )

    # 9. Test QR scanning.
    qr_token = tickets[0].get("qr_token")

    scan_body = {
        "qr_token": qr_token,
        "event_id": event_id,
    }

    status, result = request(
        8005,
        "/api/checkin/scan/",
        "POST",
        scan_body,
        staff_token,
    )

    report(
        "First QR scan accepted",
        status == 200,
        f"HTTP {status}",
    )

    # 10. Test duplicate QR scanning.
    status, result = request(
        8005,
        "/api/checkin/scan/",
        "POST",
        scan_body,
        staff_token,
    )

    report(
        "Duplicate QR scan rejected",
        status == 409,
        f"HTTP {status}",
    )

    # 11. Verify sales and attendance report.
    status, result = request(
        8006,
        f"/api/reports/summary/?event_id={event_id}",
        token=organizer_token,
    )

    summary = data_of(result)

    report(
        "Sales and attendance report",
        status == 200,
        f"HTTP {status}",
    )

    if status == 200 and isinstance(summary, dict):
        report(
            "Report figures",
            int(summary.get("tickets_sold", 0)) == 2
            and int(summary.get("attendance", 0)) == 1,
            f"sold={summary.get('tickets_sold')}, "
            f"attendance={summary.get('attendance')}, "
            f"revenue={summary.get('total_revenue')}",
        )

    # 12. Verify notification record.
    verify_notification(order_id)

    print("\n" + "=" * 48)
    print(f"INTEGRATION TEST PASSED: {passed} checks")
    print(f"Test event ID: {event_id}")
    print(f"Successful order ID: {order_id}")
    print("Test accounts and event remain in the Docker databases.")
    print("No real payment was made.")


if __name__ == "__main__":
    main()
