# User Service (port 8001)

## Run on your laptop

    python -m venv venv
    venv\Scripts\activate          (Mac/Linux: source venv/bin/activate)
    pip install -r requirements.txt
    set DEBUG=1                    (PowerShell: $env:DEBUG="1", Mac/Linux: export DEBUG=1)
    python manage.py migrate
    python manage.py createsuperuser
    python manage.py runserver 8001

Run tests (with DEBUG=1 set): `python manage.py test`

## Endpoints

| Method | Path | Who | Body |
|---|---|---|---|
| POST | /api/users/register/ | anyone | username, email, password, role (attendee or organizer) |
| POST | /api/users/login/ | anyone | username, password |
| POST | /api/users/refresh/ | anyone with refresh token | refresh |
| GET | /api/users/me/ | logged in | |
| GET | /api/users/ | admin | |

Login gives back `access`, `refresh` and `user`.
Send the token like this: `Authorization: Bearer <access>`

Gate staff: register the person normally, then an admin changes the role
at /admin/ (easiest while running locally with DEBUG=1).

## For the other services

- Use the same `JWT_SECRET` in every service.
- The token has `user_id` (UUID as text) and `role` (admin, organizer, attendee, gate_staff).
- Use `JWTStatelessUserAuthentication` from simplejwt, because your service
  does not have the users table. Then read `request.user.id` and
  `request.auth['role']`.

## For Docker Compose and Nginx

Set SECRET_KEY, JWT_SECRET, ALLOWED_HOSTS and DB_HOST, DB_NAME, DB_USER, DB_PASSWORD.
In Nginx add `proxy_set_header Host $host;`. Django rejects host names with
an underscore like `user_service`.
