# Integration notes for Member 4's services

## Agree these with the team before integrating

**Member 1 (User Service).** JWTs must be HS256, signed with `JWT_SIGNING_KEY`, and carry
`user_id`, `role`, `email`, `exp`. SimpleJWT does not add `role` or `email` by default.
Roles: admin, organizer, attendee, gate_staff (case, spaces and hyphens are tolerated).

**Member 2 (Event Service).** `GET /api/events/{id}/` must return (optionally inside `data`):

```json
{"id": "uuid", "title": "Demo", "status": "published", "organizer_id": "uuid",
 "ticket_types": [{"id": "uuid", "name": "VIP", "price": "150.00", "quantity": 100}]}
```

`quantity` is the TOTAL capacity. Ticket Service tracks what is sold; Event Service must not
decrease it. Ticket type ids must be UUIDs. Different field names: edit `tickets/clients.py` only.

**Member 3 (Frontend/Gateway).**
- Purchase body: `{event_id, ticket_type_id, quantity (1-10), payment_method, simulate}`.
  Send an `Idempotency-Key` header (one UUID per checkout) so a double click buys once.
- Purchase status: 201 paid, 202 payment pending, 402 declined, 409 sold out.
- Scan body: `{qr_token, event_id (optional)}`. The QR image encodes only the token.
- Success: `{"success": true, "data": ...}`. Error:
  `{"success": false, "error": {"code", "message", "details"}}`.
- Never route `/internal/` through the gateway.
- Docker hostnames must not contain underscores (Django rejects the Host header).

## Extra endpoints
- `GET /api/tickets/{id}/`
- `GET /health/` on every service
- Internal (need `X-Service-Token`): `/internal/tickets/check-in/`, `/internal/tickets/stats/`,
  `/internal/payments/by-order/{id}/`, `/internal/notifications/purchase/`

## Databases
```sql
CREATE DATABASE ticket_db;
CREATE DATABASE payment_db;
CREATE DATABASE checkin_db;
CREATE DATABASE report_db;
```

## Compose fragment (for whoever owns docker-compose.yml; not tested with Docker)
Assumes a PostgreSQL service named `db`. In each service's `.env` set `DB_HOST=db`, add its
hostname to `ALLOWED_HOSTS`, and use these URLs:
`http://ticket-service:8003`, `http://payment-service:8004`,
`http://notification-report-service:8006`, plus Member 2's Event Service URL.

```yaml
  ticket-service:
    build: ./services/ticket_service
    env_file: ./services/ticket_service/.env
    depends_on: [db]
  payment-service:
    build: ./services/payment_service
    env_file: ./services/payment_service/.env
    depends_on: [db]
  checkin-service:
    build: ./services/checkin_service
    env_file: ./services/checkin_service/.env
    depends_on: [db]
  notification-report-service:
    build: ./services/notification_report_service
    env_file: ./services/notification_report_service/.env
    depends_on: [db]
```

## Pending payments
If Payment Service does not answer, the order stays `pending` and keeps its seats.
Run `python manage.py reconcile_orders` in ticket_service to settle orders older than 5 minutes.

## Known limits
- Reports without `event_id` list only ticket types that have had a purchase attempt.
- Any gate staff member can scan any event unless the scanner sends `event_id`.
- Payments are mock only. Email prints to the console unless `EMAIL_BACKEND` is configured.
