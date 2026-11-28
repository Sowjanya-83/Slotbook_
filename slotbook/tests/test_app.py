import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pytest
from werkzeug.security import generate_password_hash

from app import app
from database import get_db_connection

TEST_DATE = "2026-11-27"
TEST_TIME = "10:00"


@pytest.fixture
def client(tmp_path, monkeypatch):
    """Create an isolated SQLite database for each test."""
    test_db = tmp_path / "test_slotbook.db"
    monkeypatch.setenv("SLOTBOOK_TEST_DB", str(test_db))

    app.config["TESTING"] = True
    app.config["SECRET_KEY"] = "test-secret-key"
    app.config["TEST_NOW"] = datetime(2026, 11, 26, 9, 0)

    working_hours = {
        day: {"open": "10:00", "close": "16:00"}
        for day in (
            "Monday", "Tuesday", "Wednesday",
            "Thursday", "Friday", "Saturday"
        )
    }

    conn = get_db_connection()
    conn.executescript("""
        CREATE TABLE branches (
            branch_id TEXT PRIMARY KEY,
            branch_name TEXT NOT NULL,
            city TEXT NOT NULL,
            total_counters INTEGER NOT NULL,
            working_hours TEXT NOT NULL,
            holidays TEXT DEFAULT '[]'
        );
        CREATE TABLE customers (
            customer_id TEXT PRIMARY KEY,
            customer_name TEXT NOT NULL
        );
        CREATE TABLE staff (
            staff_id TEXT PRIMARY KEY,
            staff_name TEXT NOT NULL,
            branch_id TEXT NOT NULL,
            password_hash TEXT
        );
        CREATE TABLE bookings (
            booking_id TEXT PRIMARY KEY,
            customer_id TEXT NOT NULL,
            branch_id TEXT NOT NULL,
            booking_date TEXT NOT NULL,
            slot_time TEXT NOT NULL,
            status TEXT NOT NULL
        );
        CREATE TABLE waitlist (
            waitlist_id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id TEXT NOT NULL,
            branch_id TEXT NOT NULL,
            booking_date TEXT NOT NULL,
            slot_time TEXT NOT NULL,
            position INTEGER NOT NULL
        );
        CREATE INDEX idx_bookings_slot
        ON bookings(branch_id, booking_date, slot_time);
        CREATE INDEX idx_waitlist_slot
        ON waitlist(branch_id, booking_date, slot_time);
    """)

    for branch_id, name, city, counters in [
        ("BR1", "Kadri Branch", "Mangaluru", 2),
        ("BR2", "Udupi Branch", "Udupi", 1),
    ]:
        conn.execute(
            """
            INSERT INTO branches
            (branch_id, branch_name, city, total_counters,
             working_hours, holidays)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (branch_id, name, city, counters,
             json.dumps(working_hours), json.dumps([])),
        )

    customers = [
        ("CU1", "Asha Rao"), ("CU2", "Ravi Kamath"),
        ("CU3", "Farhan Sheikh"), ("CU4", "Deepa Nayak"),
        ("CU5", "Kiran Bhat"), ("CU6", "Meera Hegde"),
        ("CU7", "Suresh Pai"), ("CU8", "Arjun Shenoy"),
    ]
    conn.executemany(
        "INSERT INTO customers (customer_id, customer_name) VALUES (?, ?)",
        customers,
    )

    for staff_id, name, branch_id, password in [
        ("ST1", "Priya Kini", "BR1", "Staff@123"),
        ("ST2", "Naveen Acharya", "BR2", "Staff@456"),
    ]:
        conn.execute(
            """
            INSERT INTO staff
            (staff_id, staff_name, branch_id, password_hash)
            VALUES (?, ?, ?, ?)
            """,
            (staff_id, name, branch_id, generate_password_hash(password)),
        )

    conn.commit()
    conn.close()

    with app.test_client() as test_client:
        yield test_client

    app.config.pop("TEST_NOW", None)


def insert_booking(
    customer_id, branch_id="BR1", booking_date=TEST_DATE,
    slot_time=TEST_TIME, status="BOOKED", booking_id=None
):
    """Insert a booking directly into the test database."""
    conn = get_db_connection()
    if booking_id is None:
        booking_id = (
            f"TEST-{customer_id}-{branch_id}-{booking_date}-{slot_time}-{status}"
        )
    conn.execute(
        """
        INSERT INTO bookings
        (booking_id, customer_id, branch_id, booking_date, slot_time, status)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (booking_id, customer_id, branch_id, booking_date, slot_time, status),
    )
    conn.commit()
    conn.close()
    return booking_id


def insert_waitlist(
    customer_id, branch_id="BR1", booking_date=TEST_DATE,
    slot_time=TEST_TIME, position=1
):
    conn = get_db_connection()
    cursor = conn.execute(
        """
        INSERT INTO waitlist
        (customer_id, branch_id, booking_date, slot_time, position)
        VALUES (?, ?, ?, ?, ?)
        """,
        (customer_id, branch_id, booking_date, slot_time, position),
    )
    conn.commit()
    waitlist_id = cursor.lastrowid
    conn.close()
    return waitlist_id


def staff_login(client, staff_id="ST1", password="Staff@123"):
    return client.post(
        "/staff-login",
        json={"staff_id": staff_id, "password": password},
    )


def set_test_time(value):
    app.config["TEST_NOW"] = datetime.fromisoformat(value)


def get_booking_status(booking_id):
    conn = get_db_connection()
    row = conn.execute(
        "SELECT status FROM bookings WHERE booking_id = ?",
        (booking_id,),
    ).fetchone()
    conn.close()
    return row["status"] if row else None


# 1-14: Basic routes and existing functionality

def test_home_page(client):
    assert client.get("/").status_code == 200


def test_get_branches(client):
    response = client.get("/branches")
    assert response.status_code == 200
    data = response.get_json()
    assert isinstance(data, list)
    assert len(data) == 2
    assert data[0]["branch_id"] == "BR1"


def test_available_slots(client):
    response = client.get(
        "/available-slots",
        query_string={"branch_id": "BR1", "date": TEST_DATE},
    )
    assert response.status_code == 200
    data = response.get_json()
    assert "slots" in data
    assert isinstance(data["slots"], list)
    assert data["slots"][0]["slot_time"] == "10:00"


def test_unknown_branch_booking(client):
    response = client.post(
        "/book",
        headers={"X-User-Id": "CU1"},
        json={"branch_id": "BR999", "booking_date": TEST_DATE,
              "slot_time": TEST_TIME},
    )
    assert response.status_code == 404
    assert response.get_json()["error"] == "UNKNOWN_BRANCH"


def test_unknown_customer_booking(client):
    response = client.post(
        "/book",
        headers={"X-User-Id": "CU999"},
        json={"branch_id": "BR1", "booking_date": TEST_DATE,
              "slot_time": TEST_TIME},
    )
    assert response.status_code == 404
    assert response.get_json()["error"] == "UNKNOWN_CUSTOMER"


def test_successful_booking(client):
    response = client.post(
        "/book",
        headers={"X-User-Id": "CU1"},
        json={"branch_id": "BR1", "booking_date": TEST_DATE,
              "slot_time": TEST_TIME},
    )
    assert response.status_code == 201
    data = response.get_json()
    assert data["status"] == "BOOKED"
    assert data["booking_id"]


def test_duplicate_booking(client):
    payload = {"branch_id": "BR1", "booking_date": TEST_DATE,
               "slot_time": TEST_TIME}
    headers = {"X-User-Id": "CU1"}
    first = client.post("/book", headers=headers, json=payload)
    second = client.post("/book", headers=headers, json=payload)
    assert first.status_code == 201
    assert second.status_code == 400
    assert second.get_json()["error"] == "ALREADY_BOOKED_THAT_DAY"


def test_customer_booking_history(client):
    response = client.get(
        "/my-bookings-data", headers={"X-User-Id": "CU1"}
    )
    assert response.status_code == 200
    data = response.get_json()
    assert "bookings" in data
    assert "waitlist" in data


def test_waitlist_api_when_slot_is_available(client):
    response = client.post(
        "/waitlist",
        headers={"X-User-Id": "CU1"},
        json={"branch_id": "BR1", "booking_date": TEST_DATE,
              "slot_time": TEST_TIME},
    )
    assert response.status_code == 400
    assert response.get_json()["error"] == "SLOT_AVAILABLE"


def test_staff_login_success(client):
    response = staff_login(client)
    assert response.status_code == 200
    assert response.get_json()["staff_id"] == "ST1"


def test_staff_login_wrong_password(client):
    response = staff_login(client, password="WrongPassword")
    assert response.status_code == 401


def test_staff_dashboard_requires_login(client):
    response = client.get(
        "/staff-bookings", query_string={"date": TEST_DATE}
    )
    assert response.status_code == 401
    assert response.get_json()["error"] == "STAFF_LOGIN_REQUIRED"


def test_staff_logout(client):
    staff_login(client)
    response = client.get("/staff-logout", follow_redirects=False)
    assert response.status_code == 302
    protected = client.get(
        "/staff-bookings", query_string={"date": TEST_DATE}
    )
    assert protected.status_code == 401


def test_slot_view(client):
    response = client.get(
        "/slot-view",
        query_string={"branch_id": "BR1", "date": TEST_DATE,
                      "slot_time": TEST_TIME},
    )
    assert response.status_code == 200
    data = response.get_json()
    assert "bookings" in data
    assert "waitlist" in data


# 15-29: Booking validation and capacity

def test_booking_without_customer_header(client):
    response = client.post(
        "/book",
        json={"branch_id": "BR1", "booking_date": TEST_DATE,
              "slot_time": TEST_TIME},
    )
    assert response.status_code == 401
    assert response.get_json()["error"] == "UNKNOWN_CUSTOMER"


def test_booking_with_missing_date_or_time(client):
    response = client.post(
        "/book",
        headers={"X-User-Id": "CU1"},
        json={"branch_id": "BR1", "booking_date": TEST_DATE},
    )
    assert response.status_code == 400
    assert response.get_json()["error"] == "INVALID_SLOT"


def test_booking_invalid_slot_time(client):
    response = client.post(
        "/book",
        headers={"X-User-Id": "CU1"},
        json={"branch_id": "BR1", "booking_date": TEST_DATE,
              "slot_time": "09:00"},
    )
    assert response.status_code == 400
    assert response.get_json()["error"] == "INVALID_SLOT"


def test_booking_past_date(client):
    response = client.post(
        "/book",
        headers={"X-User-Id": "CU1"},
        json={"branch_id": "BR1", "booking_date": "2026-11-25",
              "slot_time": TEST_TIME},
    )
    assert response.status_code == 400
    assert response.get_json()["error"] == "INVALID_SLOT"


def test_booking_time_already_passed(client):
    set_test_time("2026-11-27T10:01:00")
    response = client.post(
        "/book",
        headers={"X-User-Id": "CU1"},
        json={"branch_id": "BR1", "booking_date": TEST_DATE,
              "slot_time": TEST_TIME},
    )
    assert response.status_code == 400
    assert response.get_json()["error"] == "SLOT_IN_PAST"


def test_booking_more_than_14_days_ahead(client):
    response = client.post(
        "/book",
        headers={"X-User-Id": "CU1"},
        json={"branch_id": "BR1", "booking_date": "2026-12-11",
              "slot_time": TEST_TIME},
    )
    assert response.status_code == 400
    assert response.get_json()["error"] == "TOO_FAR_AHEAD"


def test_booking_exactly_14_days_ahead_is_allowed(client):
    response = client.post(
        "/book",
        headers={"X-User-Id": "CU1"},
        json={"branch_id": "BR1", "booking_date": "2026-12-10",
              "slot_time": TEST_TIME},
    )
    assert response.status_code == 201


def test_booking_on_sunday_branch_closed(client):
    response = client.post(
        "/book",
        headers={"X-User-Id": "CU1"},
        json={"branch_id": "BR1", "booking_date": "2026-11-29",
              "slot_time": TEST_TIME},
    )
    assert response.status_code == 400
    assert response.get_json()["error"] == "BRANCH_CLOSED"


def test_booking_on_branch_holiday(client):
    conn = get_db_connection()
    conn.execute(
        "UPDATE branches SET holidays = ? WHERE branch_id = 'BR1'",
        (json.dumps([TEST_DATE]),),
    )
    conn.commit()
    conn.close()

    response = client.post(
        "/book",
        headers={"X-User-Id": "CU1"},
        json={"branch_id": "BR1", "booking_date": TEST_DATE,
              "slot_time": TEST_TIME},
    )
    assert response.status_code == 400
    assert response.get_json()["error"] == "BRANCH_CLOSED"


def test_customer_cannot_book_two_slots_on_same_day(client):
    headers = {"X-User-Id": "CU1"}
    first = client.post(
        "/book", headers=headers,
        json={"branch_id": "BR1", "booking_date": TEST_DATE,
              "slot_time": "10:00"},
    )
    second = client.post(
        "/book", headers=headers,
        json={"branch_id": "BR1", "booking_date": TEST_DATE,
              "slot_time": "10:30"},
    )
    assert first.status_code == 201
    assert second.status_code == 400
    assert second.get_json()["error"] == "ALREADY_BOOKED_THAT_DAY"


def test_customer_cannot_have_more_than_two_future_bookings(client):
    insert_booking("CU1", booking_date="2026-11-27", slot_time="10:00")
    insert_booking("CU1", booking_date="2026-11-28", slot_time="10:00",
                   booking_id="FUTURE-2")
    response = client.post(
        "/book",
        headers={"X-User-Id": "CU1"},
        json={"branch_id": "BR1", "booking_date": "2026-11-30",
              "slot_time": "10:00"},
    )
    assert response.status_code == 400
    assert response.get_json()["error"] == "TOO_MANY_BOOKINGS"


def test_checked_in_booking_does_not_count_as_active_future_booking(client):
    insert_booking("CU1", booking_date="2026-11-27",
                   slot_time="10:00", status="CHECKED_IN")
    response = client.post(
        "/book",
        headers={"X-User-Id": "CU1"},
        json={"branch_id": "BR1", "booking_date": "2026-11-28",
              "slot_time": "10:00"},
    )
    assert response.status_code == 201


def test_booking_rejected_when_slot_is_full(client):
    insert_booking("CU1", booking_id="FULL-1")
    insert_booking("CU2", booking_id="FULL-2")
    response = client.post(
        "/book",
        headers={"X-User-Id": "CU3"},
        json={"branch_id": "BR1", "booking_date": TEST_DATE,
              "slot_time": TEST_TIME},
    )
    assert response.status_code == 400
    assert response.get_json()["error"] == "SLOT_FULL"


def test_waitlist_join_succeeds_when_slot_is_full(client):
    insert_booking("CU1", booking_id="WL-FULL-1")
    insert_booking("CU2", booking_id="WL-FULL-2")
    response = client.post(
        "/waitlist",
        headers={"X-User-Id": "CU3"},
        json={"branch_id": "BR1", "booking_date": TEST_DATE,
              "slot_time": TEST_TIME},
    )
    assert response.status_code == 201
    assert response.get_json()["position"] == 1


def test_customer_cannot_join_same_waitlist_twice(client):
    insert_booking("CU1", booking_id="DUP-WL-1")
    insert_booking("CU2", booking_id="DUP-WL-2")
    insert_waitlist("CU3")
    response = client.post(
        "/waitlist",
        headers={"X-User-Id": "CU3"},
        json={"branch_id": "BR1", "booking_date": TEST_DATE,
              "slot_time": TEST_TIME},
    )
    assert response.status_code == 400
    assert response.get_json()["error"] == "ALREADY_WAITLISTED"


# 30-38: Cancellation, rescheduling and waitlist promotion

def test_customer_can_cancel_booking(client):
    booking_id = insert_booking("CU1")
    response = client.post(
        "/cancel", headers={"X-User-Id": "CU1"},
        json={"booking_id": booking_id},
    )
    assert response.status_code == 200
    assert get_booking_status(booking_id) == "CANCELLED"


def test_cancellation_rejected_inside_two_hour_window(client):
    set_test_time("2026-11-27T08:01:00")
    booking_id = insert_booking("CU1")
    response = client.post(
        "/cancel", headers={"X-User-Id": "CU1"},
        json={"booking_id": booking_id},
    )
    assert response.status_code == 400
    assert response.get_json()["error"] == "CANCELLATION_TOO_LATE"


def test_customer_cannot_cancel_another_customers_booking(client):
    booking_id = insert_booking("CU1")
    response = client.post(
        "/cancel", headers={"X-User-Id": "CU2"},
        json={"booking_id": booking_id},
    )
    assert response.status_code == 404
    assert response.get_json()["error"] == "INVALID_BOOKING_ID"


def test_cancelled_booking_cannot_be_cancelled_again(client):
    booking_id = insert_booking("CU1", status="CANCELLED")
    response = client.post(
        "/cancel", headers={"X-User-Id": "CU1"},
        json={"booking_id": booking_id},
    )
    assert response.status_code == 400
    assert response.get_json()["error"] == "BOOKING_NOT_CANCELLABLE"


def test_customer_can_reschedule_booking(client):
    old_id = insert_booking("CU1")
    response = client.post(
        "/reschedule", headers={"X-User-Id": "CU1"},
        json={"booking_id": old_id, "new_date": "2026-11-28",
              "new_time": "10:00"},
    )
    assert response.status_code == 200
    assert get_booking_status(old_id) == "RESCHEDULED"
    new_id = response.get_json()["new_booking_id"]
    assert get_booking_status(new_id) == "BOOKED"


def test_reschedule_to_same_slot_is_rejected(client):
    booking_id = insert_booking("CU1")
    response = client.post(
        "/reschedule", headers={"X-User-Id": "CU1"},
        json={"booking_id": booking_id, "new_date": TEST_DATE,
              "new_time": TEST_TIME},
    )
    assert response.status_code == 400
    assert response.get_json()["error"] == "SAME_SLOT"


def test_reschedule_to_full_slot_is_rejected(client):
    old_id = insert_booking("CU1", booking_id="RESCHEDULE-OLD")
    insert_booking("CU2", booking_date="2026-11-28",
                   booking_id="RESCHEDULE-FULL-1")
    insert_booking("CU3", booking_date="2026-11-28",
                   booking_id="RESCHEDULE-FULL-2")
    response = client.post(
        "/reschedule", headers={"X-User-Id": "CU1"},
        json={"booking_id": old_id, "new_date": "2026-11-28",
              "new_time": "10:00"},
    )
    assert response.status_code == 400
    assert response.get_json()["error"] == "SLOT_FULL"
    assert get_booking_status(old_id) == "BOOKED"


def test_reschedule_rejected_inside_two_hour_window(client):
    set_test_time("2026-11-27T08:01:00")
    booking_id = insert_booking("CU1")
    response = client.post(
        "/reschedule", headers={"X-User-Id": "CU1"},
        json={"booking_id": booking_id, "new_date": "2026-11-28",
              "new_time": "10:00"},
    )
    assert response.status_code == 400
    assert response.get_json()["error"] == "CANCELLATION_TOO_LATE"


def test_cancellation_promotes_first_waitlisted_customer(client):
    first_id = insert_booking("CU1", booking_id="PROMOTE-1")
    insert_booking("CU2", booking_id="PROMOTE-2")
    insert_waitlist("CU3", position=1)
    insert_waitlist("CU4", position=2)

    response = client.post(
        "/cancel", headers={"X-User-Id": "CU1"},
        json={"booking_id": first_id},
    )
    assert response.status_code == 200

    conn = get_db_connection()
    promoted = conn.execute(
        """
        SELECT customer_id FROM bookings
        WHERE customer_id = 'CU3' AND branch_id = 'BR1'
        AND booking_date = ? AND slot_time = ? AND status = 'BOOKED'
        """,
        (TEST_DATE, TEST_TIME),
    ).fetchone()
    remaining = conn.execute(
        "SELECT customer_id FROM waitlist WHERE branch_id = 'BR1'"
    ).fetchall()
    conn.close()

    assert promoted is not None
    assert promoted["customer_id"] == "CU3"
    assert len(remaining) == 1
    assert remaining[0]["customer_id"] == "CU4"


# 39-47: Staff, check-in, no-show and concurrent capacity

def test_staff_only_sees_appointments_for_assigned_branch(client):
    insert_booking("CU1", branch_id="BR2", booking_id="BR2-STAFF-BOOKING")
    assert staff_login(client).status_code == 200
    response = client.get(
        "/staff-bookings", query_string={"date": TEST_DATE}
    )
    assert response.status_code == 200
    data = response.get_json()
    assert data["branch_id"] == "BR1"
    assert all(b["branch_id"] == "BR1" for b in data["bookings"])


def test_checkin_requires_staff_login(client):
    booking_id = insert_booking("CU1")
    response = client.post("/check-in", json={"booking_id": booking_id})
    assert response.status_code == 401
    assert response.get_json()["error"] == "STAFF_LOGIN_REQUIRED"


def test_checkin_too_early_is_rejected(client):
    set_test_time("2026-11-27T09:44:00")
    booking_id = insert_booking("CU1")
    staff_login(client)
    response = client.post("/check-in", json={"booking_id": booking_id})
    assert response.status_code == 400
    assert response.get_json()["error"] == "CHECKIN_TOO_EARLY"


def test_checkin_at_earliest_allowed_time_succeeds(client):
    set_test_time("2026-11-27T09:45:00")
    booking_id = insert_booking("CU1")
    staff_login(client)
    response = client.post("/check-in", json={"booking_id": booking_id})
    assert response.status_code == 200
    assert get_booking_status(booking_id) == "CHECKED_IN"


def test_checkin_at_latest_allowed_time_succeeds(client):
    set_test_time("2026-11-27T10:10:00")
    booking_id = insert_booking("CU1")
    staff_login(client)
    response = client.post("/check-in", json={"booking_id": booking_id})
    assert response.status_code == 200
    assert get_booking_status(booking_id) == "CHECKED_IN"


def test_checkin_after_allowed_window_is_rejected(client):
    set_test_time("2026-11-27T10:11:00")
    booking_id = insert_booking("CU1")
    staff_login(client)
    response = client.post("/check-in", json={"booking_id": booking_id})
    assert response.status_code == 400
    assert response.get_json()["error"] == "CHECKIN_WINDOW_CLOSED"


def test_no_show_at_exact_ten_minute_boundary_is_rejected(client):
    set_test_time("2026-11-27T10:10:00")
    booking_id = insert_booking("CU1")
    staff_login(client)
    response = client.post("/no-show", json={"booking_id": booking_id})
    assert response.status_code == 400
    assert response.get_json()["error"] == "NO_SHOW_TOO_EARLY"


def test_no_show_after_ten_minute_boundary_succeeds(client):
    set_test_time("2026-11-27T10:11:00")
    booking_id = insert_booking("CU1")
    staff_login(client)
    response = client.post("/no-show", json={"booking_id": booking_id})
    assert response.status_code == 200
    assert get_booking_status(booking_id) == "NO_SHOW"


def test_simultaneous_bookings_cannot_exceed_slot_capacity(client):
    """BR2 has one counter, so only one concurrent booking may succeed."""

    def make_booking(customer_id):
        with app.test_client() as concurrent_client:
            response = concurrent_client.post(
                "/book",
                headers={"X-User-Id": customer_id},
                json={"branch_id": "BR2", "booking_date": TEST_DATE,
                      "slot_time": TEST_TIME},
            )
            return response.status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(make_booking, ["CU1", "CU2"]))

    assert results.count(201) == 1
    assert results.count(400) == 1

    conn = get_db_connection()
    count = conn.execute(
        """
        SELECT COUNT(*) AS total FROM bookings
        WHERE branch_id = 'BR2' AND booking_date = ?
        AND slot_time = ?
        AND status IN ('BOOKED', 'CHECKED_IN', 'NO_SHOW')
        """,
        (TEST_DATE, TEST_TIME),
    ).fetchone()["total"]
    conn.close()
    assert count == 1
