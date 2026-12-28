\# API Documentation



\## Overview


The Event Ticketing and Management System uses six independent backend services. Each service provides REST APIs documented using OpenAPI and Django REST Framework Spectacular.


\## Backend API Services


| Service | Port | Responsibility |

|---|---:|---|

| User Service | 8001 | User registration, authentication, and role management |

| Event Service | 8002 | Event creation, management, and publishing |

| Ticket Service | 8003 | Ticket types, ticket purchases, and QR ticket generation |

| Payment Service | 8004 | Mock payment processing |

| Check-in Service | 8005 | QR ticket scanning and duplicate check-in prevention |

| Notification and Report Service | 8006 | Purchase notifications and sales and attendance reports |



\## OpenAPI Schema Files



The `schemas` folder contains the OpenAPI specifications for all six backend services.



\- `user-service.yaml`

\- `event-service.yaml`

\- `ticket-service.yaml`

\- `payment-service.yaml`

\- `checkin-service.yaml`

\- `notification-report-service.yaml`



\## Interactive API Documentation



When the backend services are running, their interactive Swagger documentation can be accessed locally:



| Service | Swagger URL |

|---|---|

| User Service | http://localhost:8001/api/docs/ |

| Event Service | http://localhost:8002/api/docs/ |

| Ticket Service | http://localhost:8003/api/docs/ |

| Payment Service | http://localhost:8004/api/docs/ |

| Check-in Service | http://localhost:8005/api/docs/ |

| Notification and Report Service | http://localhost:8006/api/docs/ |



\## Technology



\- Django REST Framework

\- drf-spectacular

\- OpenAPI

\- Swagger UI



\*\*Note:\*\* The URLs above are local development addresses. They are accessible when the corresponding services are running on the machine hosting the project.

