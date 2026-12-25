
# Event Ticketing and Management System

## 1. Project Overview

The **Event Ticketing and Management System** is a web-based platform designed to simplify event organization, ticket purchasing, payment processing, and attendee check-in.

The system allows event organizers to create and manage events, attendees to browse events and purchase tickets, and gate staff to verify tickets using QR codes.

It is built using a microservices architecture, where each service handles a specific business function and communicates with other services through REST APIs.

## 2. Objectives

- Provide a centralized platform for event management.
- Enable organizers to create and manage events and ticket types.
- Allow attendees to browse events and purchase tickets online.
- Support secure authentication and role-based access control.
- Process ticket payments.
- Generate unique QR codes for purchased tickets.
- Verify tickets and prevent duplicate check-ins.
- Generate reports on ticket sales, revenue, and attendance.

## 3. Technologies Used

| Technology | Purpose |
|---|---|
| Python | Backend development |
| Django | Backend framework |
| Django REST Framework | REST API development |
| React | Frontend development |
| PostgreSQL | Database management |
| JWT | User authentication |
| Nginx | API Gateway |
| QR Code | Ticket generation and verification |

## 4. System Architecture

The system follows a microservices architecture consisting of six independent backend services, a frontend application, and an API Gateway.

### Backend Services

| Service | Port | Responsibility |
|---|---:|---|
| User Service | 8001 | User registration, login, authentication, and roles |
| Event Service | 8002 | Event and ticket type management |
| Ticket Service | 8003 | Ticket reservations, purchases, and generation |
| Payment Service | 8004 | Payment processing |
| Check-in Service | 8005 | QR code validation and attendee check-in |
| Notification and Report Service | 8006 | Notifications and system reports |

### Frontend and API Gateway

- **React:** Provides an interactive user interface for the system.
- **Nginx:** Serves as the API Gateway, routing client requests to the appropriate backend services.

## 5. User Roles

The system supports four user roles:

- **Admin:** Manages users and oversees system operations.
- **Organizer:** Creates events, manages event information, and configures ticket types.
- **Attendee:** Browses events and purchases tickets.
- **Gate Staff:** Scans QR codes and verifies tickets at event entrances.

## 6. Main System Workflow

1. Organizers register and log in to the platform.
2. Organizers create events and configure ticket types, prices, and quantities.
3. Attendees browse published events and select tickets.
4. The Ticket Service reserves the requested ticket quantity.
5. The Payment Service processes the payment.
6. After successful payment and reservation confirmation, the system generates a ticket with a unique QR code.
7. Gate staff scan the QR code at the event entrance.
8. The Check-in Service validates the ticket and records attendance.
9. Previously used tickets are rejected to prevent duplicate entry.
10. The reporting service provides information about ticket sales, revenue, and attendance.

## 7. Project Structure

```text
Event-ticketing-system/
│
├── services/
│   ├── user_service/
│   ├── event_service/
│   ├── ticket_service/
│   ├── payment_service/
│   ├── checkin_service/
│   └── notification_report_service/
│
├── frontend/
│
├── gateway/
│
└── README.md
```

## 8. Installation and Setup

### Prerequisites

- Python
- PostgreSQL
- Node.js and npm
- Git

### Clone the Repository

```bash
git clone <repository-url>
cd Event-ticketing-system
```

### Backend Setup

Navigate to the required service directory:

```bash
cd services/user_service
```

Create and activate a virtual environment:

```bash
python -m venv venv
venv\Scripts\activate
```

Install the required dependencies:

```bash
pip install -r requirements.txt
```

Configure the environment variables and database connection for the service.

Apply database migrations:

```bash
python manage.py migrate
```

Start the service:

```bash
python manage.py runserver 8001
```

Repeat the setup for the other backend services using their respective configurations and ports.

### Service URLs

| Service | URL |
|---|---|
| User Service | http://127.0.0.1:8001 |
| Event Service | http://127.0.0.1:8002 |
| Ticket Service | http://127.0.0.1:8003 |
| Payment Service | http://127.0.0.1:8004 |
| Check-in Service | http://127.0.0.1:8005 |
| Notification and Report Service | http://127.0.0.1:8006 |

## 9. Authentication and Security

The system incorporates security mechanisms to protect user accounts and transactions:

- JWT-based authentication.
- Secure password hashing.
- Role-based access control.
- Protected API endpoints.
- Shared service-token authentication for internal service communication.
- Ticket reservation and inventory validation to prevent overselling.
- QR code validation to prevent unauthorized and duplicate check-ins.

## 10. Database Management

Each microservice maintains its own database to ensure service independence and separation of responsibilities.

| Database | Responsible Service |
|---|---|
| user_db | User Service |
| event_db | Event Service |
| ticket_db | Ticket Service |
| payment_db | Payment Service |
| checkin_db | Check-in Service |
| report_db | Notification and Report Service |

## 11. Testing

The system includes backend tests to verify individual service functionality and business rules.

Testing covers:

- User registration and authentication.
- Role-based access permissions.
- Event creation and management.
- Ticket type and inventory management.
- Ticket reservation and purchasing.
- Payment processing.
- QR code generation and validation.
- Duplicate check-in prevention.
- Notification and report functionality.


## 12. Conclusion

The Event Ticketing and Management System provides an integrated solution for managing the event lifecycle, from event creation and ticket sales to payment processing and attendee verification.

Its microservices architecture promotes modularity, maintainability, and independent service management while providing a centralized platform for organizers, attendees, administrators, and gate staff.

## 13. License

This project was developed for academic purposes as part of a Software Engineering group project.

