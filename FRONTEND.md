# Frontend and API gateway (Member 3)

Copy the contents of this folder into the root of Event-ticketing-system.

## Run for development
1. Start the services on ports 8001 to 8006.
2. `cd frontend`, then `npm install` and `npm run dev`. Open http://localhost:5173.
Commit package-lock.json as well (the Dockerfile needs it).

## Run with Docker
Copy docker-compose.rest.yml next to the team compose file, then run
`docker compose -f docker-compose.yml -f docker-compose.rest.yml up --build` and open http://localhost:8080.
This has not been run in Docker yet.

## Shared settings
- Every service reads `JWT_SECRET`, with the same value (32+ characters).
- Hostnames: user-service:8001, event-service:8002, ticket-service:8003, payment-service:8004, checkin-service:8005, notification-report-service:8006.
- Event Service needs `ALLOWED_HOSTS=localhost,event-service`. User Service needs `localhost` in its list.

## To do
- Member 4's four services still read `JWT_SIGNING_KEY`. From the project root (Git Bash or Linux), run:
  `sed -i 's/JWT_SIGNING_KEY"\]/JWT_SECRET"]/; s/^JWT_SIGNING_KEY=/JWT_SECRET=/' services/{ticket,payment,checkin,notification_report}_service/{config/settings.py,.env.example}`
  Anyone with a local .env for those services must rename the variable there too.
- Create the four databases once:
  `for d in ticket_db payment_db checkin_db report_db; do docker compose exec db createdb -U postgres $d; done`
  Start `db` first with `docker compose up -d db`.
- Add the email claim to the login token (in progress).

## Demo accounts
Attendee and organizer sign up in the app. Create admin with `python manage.py createsuperuser` in user_service.
Create the gate_staff user through that service's Django admin (port 8001, /admin/) or the Django shell.

## Demo script
Organizer: create event, add ticket type, publish. Attendee: buy. Gate staff: scan, then scan again (rejected). Organizer: refresh the report.