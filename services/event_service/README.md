# Event Service (port 8002)

## Run on Windows (CMD)

    python -m venv venv
    venv\Scripts\activate
    pip install -r requirements.txt --timeout 120 --retries 10
    set DEBUG=1
    python manage.py migrate
    python manage.py seed_events
    python manage.py runserver 8002

Tests: `python manage.py test`

## Endpoints

| Method | Path | Who |
|---|---|---|
| GET | /api/events/ | anyone (published only, add ?mine=1 for your own) |
| POST | /api/events/ | organizer, admin |
| GET | /api/events/{id}/ | anyone if published |
| PUT/PATCH/DELETE | /api/events/{id}/ | owner or admin (delete means cancel) |
| POST | /api/events/{id}/ticket-types/ | owner or admin |

Event fields: title, description, location, start_date, end_date, status.
Ticket type fields: name, price, available_quantity.

Use the same JWT_SECRET as the user service.
