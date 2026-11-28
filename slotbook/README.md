# SlotBook – Bank Appointment Booking System

## 1. Project Overview

SlotBook is a web-based Bank Appointment Booking System developed using Python, Flask, SQLite, HTML, CSS, and JavaScript.

The system allows customers to book bank appointments online by selecting a branch, appointment date, and available time slot. Customers can also view their booking history, cancel appointments, reschedule appointments, and join a waitlist when a slot is full.

Bank staff can securely log in to the system, view appointments assigned to their branch, check in customers, and mark appointments as no-shows.

The main objective of SlotBook is to simplify appointment scheduling, reduce waiting times, and improve appointment management in banks.

## 2. Problem Statement

Traditional bank appointment scheduling can be time-consuming and inconvenient for customers. Customers may experience long waiting times and difficulties finding available appointment slots.

Manual appointment management also makes it challenging for bank staff to manage bookings, cancellations, rescheduling, and customer attendance.

Therefore, an online appointment booking system is required to simplify the scheduling process, improve appointment management, and provide better coordination between customers and bank staff.

## 3. Project Objectives

- Develop a web-based bank appointment booking system.
- Allow customers to view available bank branches.
- Display available appointment slots based on branch working hours.
- Allow customers to book, cancel, and reschedule appointments.
- Provide a waitlist when appointment slots are full.
- Allow customers to view their appointment history.
- Implement secure staff login.
- Restrict staff access to their assigned branch.
- Allow staff to check in customers and mark no-shows.


## 4. Technologies Used

| Technology        | Purpose                                       |
|-------------------|-----------------------------------------------|
| Python            | Backend programming                           |
| Flask             | Web application framework                     |
| SQLite            | Database management                           |
| HTML5             | Web page structure                            |
| CSS3              | Website styling                               |
| JavaScript        | Frontend functionality and API communication  |
| Werkzeug          | Password hashing                              |
| Pytest            | Automated testing                             |
| Git and GitHub    | Version control                               |

## 5. System Modules

### 5.1 Customer Module

- Enter customer ID.
- View available bank branches.
- Select appointment date and time.
- Book an appointment.
- View booking history.
- Cancel an existing appointment.
- Reschedule an appointment.
- Join a waitlist when a slot is full.

### 5.2 Staff Module

- Staff login with ID and password.
- Access only the assigned branch.
- View branch appointments.
- View customer booking details.
- Check in customers.
- Mark customers as no-shows.
- View appointment and waitlist information.

### 5.3 Appointment Management Module

- Generate 30-minute appointment slots.
- Check branch working hours.
- Check available capacity.
- Prevent duplicate bookings.
- Validate booking dates and times.
- Manage cancellations and rescheduling.
- Promote eligible waitlisted customers when capacity becomes available.

### 5.4 Waitlist Module

- Allow customers to join a full appointment slot's waitlist.
- Maintain waitlist positions.
- Prevent duplicate waitlist entries.
- Promote eligible customers when an appointment is cancelled or rescheduled.

## 6. System Architecture

SlotBook follows a simple three-layer architecture.

### Presentation Layer
- HTML
- CSS
- JavaScript

This layer provides the user interface and allows customers and staff to interact with the system.

### Application Layer
- Python
- Flask

This layer handles business logic, appointment validation, authentication, booking operations, cancellations, rescheduling, and waitlist management.

### Database Layer
- SQLite

This layer stores customer information, branch information, staff details, appointments, and waitlist records.

**Application Flow:**

User → HTML/CSS/JavaScript → Flask Backend → SQLite Database → Flask Response → User Interface

## 7. Database Design

The system uses SQLite as its database.

The following tables are created:

### 7.1 Branches Table

Stores bank branch information.

- branch_id
- branch_name
- city
- total_counters
- working_hours
- holidays

### 7.2 Customers Table

Stores customer information.

- customer_id
- customer_name

### 7.3 Staff Table

Stores bank staff information.

- staff_id
- staff_name
- branch_id
- password_hash

### 7.4 Bookings Table

Stores appointment details.

- booking_id
- customer_id
- branch_id
- booking_date
- slot_time
- status

### 7.5 Waitlist Table

Stores customers waiting for full appointment slots.

- waitlist_id
- customer_id
- branch_id
- booking_date
- slot_time
- position

## 8. Booking Rules and Business Logic

The system implements the following booking rules:

1. Customers must have a valid customer ID.
2. The selected branch must exist.
3. Appointments must fall within branch working hours.
4. Each appointment slot has a duration of 30 minutes.
5. Appointments cannot be booked for past dates or times.
6. Customers can book appointments up to 14 days in advance.
7. A customer cannot have multiple active appointments on the same day.
8. A customer can have a maximum of two active future bookings.
9. A full appointment slot cannot accept another booking.
10. Customers can join the waitlist when a slot is full.
11. A cancellation or rescheduling can trigger waitlist promotion.
12. Customers can cancel or reschedule only their own eligible bookings.
13. Staff members can access appointments only for their assigned branch.

## 9. API Documentation

The application provides REST API endpoints for communication between the frontend and backend.

| Method | Endpoint | Description |
|---|---|---|
| GET | `/` | Home page |
| GET | `/booking` | Booking page |
| GET | `/my-bookings` | Customer booking history page |
| GET | `/branches` | Retrieve available branches |
| GET | `/available-slots` | Retrieve available appointment slots |
| POST | `/book` | Create an appointment |
| POST | `/cancel` | Cancel an appointment |
| POST | `/reschedule` | Reschedule an appointment |
| POST | `/waitlist` | Join a waitlist |
| GET | `/my-bookings-data` | Retrieve customer bookings and waitlist |
| GET | `/slot-view` | View appointment slot details |
| GET | `/staff-login` | Staff login page |
| POST | `/staff-login` | Authenticate staff |
| GET | `/staff-dashboard` | Staff dashboard |
| GET | `/staff-bookings` | Retrieve branch appointments |
| POST | `/check-in` | Check in a customer |
| POST | `/no-show` | Mark an appointment as no-show |
| GET | `/staff-logout` | Staff logout |

### Customer Identification

Customer-related API requests use the `X-User-Id` HTTP header to identify the customer.

### Example Booking Request

**Endpoint:** `POST /book`

Request body:

```json
{
  "branch_id": "BR1",
  "booking_date": "2026-12-01",
  "slot_time": "10:00"
}
```

Example customer header:

```text
X-User-Id: CU1
```

The server validates the request and returns the booking result.

## 10. Project Folder Structure

```text
slotbook/
│
├── app.py
├── database.py
├── init_db.py
├── set_staff_passwords.py
├── requirements.txt
├── slotbook.db
│
├── data/
│   ├── branches.json
│   ├── customers.json
│   └── staff.json
│
├── templates/
│   ├── index.html
│   ├── booking.html
│   ├── my_bookings.html
│   ├── slot_dashboard.html
│   ├── staff_login.html
│   └── staff_dashboard.html
│
├── static/
│   ├── css/
│   │   └── style.css
│   │
│   └── js/
│       ├── javascript.js
│       ├── slot_dashboard.js
│       └── staff_dashboard.js
│
└── tests/
    └── test_app.py
```

## 11. Installation and Setup

### Prerequisites

- Python 3.10 
- Visual Studio Code
- Web browser
- Git (optional)

### Step 1: Clone the Repository

```bash
git clone sowjanyaks
cd slotbook
```

### Step 2: Create a Virtual Environment

```bash
python -m venv venv
```

### Step 3: Activate the Virtual Environment

For Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

### Step 4: Install Dependencies

```bash
pip install -r requirements.txt
```

### Step 5: Initialize the Database

```bash
python init_db.py
```

### Step 6: Set Staff Passwords

```bash
python set_staff_passwords.py
```

### Step 7: Run the Application

```bash
python app.py
```

Open the following URL in your browser:

http://127.0.0.1:5000/

## 12. Testing

The application uses Pytest for automated testing.

The test cases cover:

- Branch retrieval.
- Customer validation.
- Staff authentication.
- Appointment booking.
- Duplicate appointment prevention.
- Invalid date and time validation.
- Branch working hours.
- Holiday validation.
- Booking capacity.
- Cancellation rules.
- Rescheduling rules.
- Waitlist management.
- Waitlist promotion.
- Staff branch access.
- Customer check-in.
- No-show management.
- Concurrent booking attempts.

### Run Tests

```bash
pytest -v
```

The test suite contains 47 test cases. Record the actual test result when running the latest version of the project.

## 13. Security and Validation

- Staff passwords are stored using password hashing.
- Staff authentication uses Flask sessions.
- Staff access is restricted to the assigned branch.
- Customer IDs are validated before customer operations.
- Booking requests are validated on the backend.
- SQL queries use parameterized values.
- Database connections enable foreign-key enforcement.

**Note:** Customer identification currently uses an `X-User-Id` header. A production system should replace this demo mechanism with proper customer authentication and authorization.

## 14. Future Enhancements

- Customer registration and secure login.
- Email and SMS appointment reminders.
- Online payment integration.
- Downloadable appointment confirmation.
- Daily and monthly appointment reports.
- Customer waitlist cancellation.
- Admin dashboard for managing branches and staff.
- Improved analytics and reporting.
- Deployment to a cloud hosting platform.

## 15. Conclusion

SlotBook provides an organized and convenient solution for managing bank appointments. It helps customers book, cancel, and reschedule appointments without depending on manual scheduling.

The system also helps bank staff manage appointments, check in customers, and track no-shows within their assigned branches.

By using Python, Flask, SQLite, HTML, CSS, and JavaScript, SlotBook demonstrates how a web-based application can simplify appointment scheduling and improve the overall customer experience.

## 16. Author

**Project Name:** SlotBook – Bank Appointment Booking System

**Developed By:** Sowjanya K S

**Project Type:** Web Application

**Technologies:** Python, Flask, SQLite, HTML5, CSS3, JavaScript, Pytest