\# Testing Evidence



\## 1. Unit Testing



Unit tests were executed for all six backend services using Django's test framework.



| Service | Test Cases | Result |

|---|---:|---|

| User Service | 7 | Passed |

| Event Service | 15 | Passed |

| Ticket Service | 9 | Passed |

| Payment Service | 4 | Passed |

| Check-in Service | 5 | Passed |

| Notification and Report Service | 4 | Passed |

| \*\*Total\*\* | \*\*44\*\* | \*\*All Passed\*\* |



Individual test execution logs are included in this folder.



\## 2. Integration Testing



The integrated system was tested using the integration test script.



\*\*Result: 24/24 integration checks passed.\*\*



The tests verified:

\- Availability of all six backend services.

\- User registration and authentication.

\- Event creation and publication.

\- Ticket type creation and ticket purchasing.

\- Failed payment handling.

\- Ticket issuance and sold-out prevention.

\- QR code check-in and duplicate scan prevention.

\- Sales and attendance reporting.

\- Notification record creation.



See `integration-test-results.txt` for the complete results.



\## 3. Test Environment



\- Framework: Django Test Framework

\- Backend: Django REST Framework

\- Database: Isolated test databases

\- Deployment: Docker Compose for integration testing

\- Payment: Mock/sandbox payment processing



\## 4. Conclusion



All 44 unit test cases across the six backend services passed. All 24 integration checks also passed, demonstrating that the services work together across the tested user, event, ticketing, payment, check-in, notification, and reporting workflows.

