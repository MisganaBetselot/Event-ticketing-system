# Event Ticketing System

## Run
1. Copy `.env.example` to `.env` and fill in your own values.
2. `docker compose up --build`
3. In a second terminal: `python check_services.py`

## Services
| Service | Port |
| --- | --- |
| User | 8001 |
| Event | 8002 |
| Ticket | 8003 |
| Payment (mock) | 8004 |
| Check-in | 8005 |
| Notification and Report | 8006 |

Admin account: `docker compose exec user-service python manage.py createsuperuser`

Purchase emails are printed in the notification service log.

Stuck pending orders: `docker compose exec ticket-service python manage.py reconcile_orders`
