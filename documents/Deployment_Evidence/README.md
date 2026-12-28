\# Docker Deployment Evidence



\## Deployment Environment



The Event Ticketing and Management System was deployed using Docker Compose.



The deployment includes:

\- PostgreSQL database

\- Database initialization service

\- User Service

\- Event Service

\- Ticket Service

\- Payment Service

\- Check-in Service

\- Notification and Report Service

\- Nginx API Gateway



\## Deployment Verification



All six backend services and the gateway were verified as running. PostgreSQL reported a healthy status.



The application was accessed through the gateway at `http://localhost:8080`.



\## Functional Verification



The following workflows were tested in the Docker deployment:



1\. Application homepage loading.

2\. Ticket purchase using mock payment.

3\. QR ticket generation and issuance.

4\. Successful QR check-in by Gate Staff.

5\. Rejection of duplicate QR scans.

6\. Sales and attendance reporting.

7\. PDF report export.

8\. Excel report export.



\## Evidence Files



Screenshots in this folder document the deployment status, application interface, ticket issuance, QR check-in, duplicate scan prevention, reporting, and export functionality.



\## Conclusion



The application was successfully deployed and its major ticketing, check-in, and reporting workflows were verified in the Docker environment.

