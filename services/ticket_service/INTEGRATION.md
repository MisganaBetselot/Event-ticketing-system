# Event Ticketing System — Integration Testing

## 1. Purpose

This document describes the integration workflow for the Event Ticketing and Management System.

The system consists of six independently running backend services:

| Service                         | Port | Responsibility                                |
| ------------------------------- | ---: | --------------------------------------------- |
| User Service                    | 8001 | Registration, login, authentication and roles |
| Event Service                   | 8002 | Events, ticket types and ticket reservations  |
| Ticket Service                  | 8003 | Purchases, orders and QR ticket generation    |
| Payment Service                 | 8004 | Mock payment processing                       |
| Check-in Service                | 8005 | QR validation and gate check-in               |
| Notification and Report Service | 8006 | Purchase notifications and sales reports      |

The frontend and Nginx gateway are separate project components.

## 2. Prerequisites

Before running the automated integration test:

- Python and the service dependencies must be installed.
- All six backend services must be running locally.
- The services must use compatible JWT signing keys.
- Ticket Service and Event Service must use the same service-to-service token.
- The services must be connected to their configured databases.
- The User Service and Ticket Service virtual environments must exist.

The test expects these local addresses:

- User Service: `http://127.0.0.1:8001`
- Event Service: `http://127.0.0.1:8002`
- Ticket Service: `http://127.0.0.1:8003`
- Payment Service: `http://127.0.0.1:8004`
- Check-in Service: `http://127.0.0.1:8005`
- Notification and Report Service: `http://127.0.0.1:8006`

## 3. OpenAPI Documentation

Each backend service provides an OpenAPI schema and Swagger UI.

| Service                 | Swagger UI   | OpenAPI schema |
| ----------------------- | ------------ | -------------- |
| User                    | `/api/docs/` | `/api/schema/` |
| Event                   | `/api/docs/` | `/api/schema/` |
| Ticket                  | `/api/docs/` | `/api/schema/` |
| Payment                 | `/api/docs/` | `/api/schema/` |
| Check-in                | `/api/docs/` | `/api/schema/` |
| Notification and Report | `/api/docs/` | `/api/schema/` |

For example, the Ticket Service documentation is available at:

`http://127.0.0.1:8003/api/docs/`

The OpenAPI schema describes the REST endpoints, request bodies, response structures and authentication requirements.

## 4. Automated Integration Test

The integration test is located at:

`services/ticket_service/check_services.py`

Run it from the repository root:

```cmd
services\user_service\venv\Scripts\python.exe services\ticket_service\check_services.py
```

The test uses Python's standard library for HTTP requests. It also uses the existing service virtual environments to create a Gate Staff account and inspect the Notification Service database.

### Test workflow

1. Check that all six backend services are reachable.
2. Register and authenticate a new Organizer.
3. Register and authenticate a new Attendee.
4. Create a Gate Staff account using the User Service Django model.
5. Create an event as the Organizer.
6. Publish the event.
7. Create a ticket type with a capacity of two.
8. Simulate a declined payment and verify the HTTP 402 response.
9. Purchase two tickets successfully.
10. Verify that two valid tickets are issued.
11. Attempt another purchase and verify that the sold-out request is rejected.
12. Scan one QR ticket as Gate Staff.
13. Attempt to scan the same ticket again and verify that it is rejected.
14. Retrieve the event sales and attendance report.
15. Verify that a notification record exists for the successful order.

### Expected results

| Scenario                            | Expected result                  |
| ----------------------------------- | -------------------------------- |
| All six services reachable          | HTTP 200 for each OpenAPI schema |
| Organizer and Attendee registration | HTTP 201                         |
| Login                               | HTTP 200                         |
| Event creation                      | HTTP 201                         |
| Event publishing                    | HTTP 200                         |
| Ticket type creation                | HTTP 201                         |
| Simulated payment decline           | HTTP 402                         |
| Successful purchase                 | HTTP 201                         |
| Two tickets issued                  | Both have `valid` status         |
| Purchase beyond capacity            | HTTP 409                         |
| First QR scan                       | HTTP 200                         |
| Duplicate QR scan                   | HTTP 409                         |
| Report retrieval                    | HTTP 200                         |
| Report sales count                  | 2 tickets                        |
| Report attendance count             | 1 attendee                       |
| Notification record                 | `simulated` or `sent`            |

The test prints a PASS or FAIL result for each check. It terminates when a required check fails.

## 5. Service-to-Service Integration

The backend services communicate through REST APIs.

### Ticket purchase

The purchase workflow is:

1. Ticket Service retrieves event and ticket type information from Event Service.
2. Ticket Service creates a pending order.
3. Ticket Service requests a reservation from Event Service.
4. Ticket Service requests mock payment processing from Payment Service.
5. On successful payment, Ticket Service confirms the reservation.
6. Ticket Service issues QR tickets.
7. Ticket Service sends a purchase notification request to Notification and Report Service.

If payment fails, the reservation is released and no valid tickets are issued.

The Payment Service is a sandbox implementation. It does not transfer real money.

### QR check-in

1. Gate Staff authenticates with the User Service.
2. Gate Staff submits the QR token to Check-in Service.
3. Check-in Service forwards the request to Ticket Service's internal check-in endpoint.
4. Ticket Service validates the ticket and marks it as used.
5. A repeated scan is rejected.

### Reporting

Notification and Report Service retrieves ticket statistics from Ticket Service through an authenticated internal endpoint. Organizers can retrieve reports for their own events, while administrators have broader access.

## 6. Authentication and Internal Security

User-facing APIs use JWT authentication.

Internal service-to-service endpoints use the `X-Service-Token` HTTP header.

The JWT signing key must be consistent across services that validate the same user tokens. The service token must also match between the calling and receiving services.

Do not commit `.env` files, passwords, JWT secrets or service tokens to GitHub.

## 7. Test Data and Cleanup

The integration test creates new accounts and a new event using a unique run identifier.

It does not automatically delete test records. This preserves the test evidence for inspection but means repeated runs create additional test data.

The test uses simulated payments only. No real payment is made.

## 8. Limitations

- Notification verification reads the Notification Service database directly; the current public API does not provide a notification retrieval endpoint.
- The test verifies backend integration and does not automate browser-based frontend testing.
- The test requires all six services to be started before execution.
- A successful local integration test does not by itself prove that the Docker deployment works.
- Email notification status may be `simulated` depending on the configured email backend.

## 9. Evidence

After running the test, retain the terminal output showing the PASS results.

The OpenAPI documentation can also be demonstrated by opening each service's Swagger UI while the services are running.
