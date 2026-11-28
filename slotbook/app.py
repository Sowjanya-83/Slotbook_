
import os
import json
import sqlite3
from datetime import datetime, date, time, timedelta
from functools import wraps

from flask import (
    Flask,
    jsonify,
    request,
    render_template,
    session,
    redirect,
    url_for
)

from werkzeug.security import check_password_hash

from database import get_db_connection


# --------------------------------------------------
# FLASK APPLICATION CONFIGURATION
# --------------------------------------------------

app = Flask(__name__)

app.secret_key = os.environ.get(
    "SECRET_KEY",
    "slotbook-development-secret-key"
)

app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=8)


# --------------------------------------------------
# DATABASE AND HELPER FUNCTIONS
# --------------------------------------------------

def get_current_datetime():
    """Return current time or test-controlled time."""

    test_now = app.config.get("TEST_NOW")

    if test_now:
        if isinstance(test_now, str):
            return datetime.fromisoformat(test_now)
        return test_now

    return datetime.now()


def parse_json_field(value):
    """Convert JSON database fields into Python objects."""

    if isinstance(value, (dict, list)):
        return value

    if not value:
        return {}

    try:
        return json.loads(value)
    except (ValueError, TypeError):
        return {}


def generate_booking_id():
    """Generate a unique booking ID."""

    return "BK" + datetime.now().strftime("%Y%m%d%H%M%S%f")


def get_current_customer(conn):
    """Get customer identity from request header."""

    customer_id = request.headers.get("X-User-Id")

    if not customer_id:
        return None

    return conn.execute(
        """
        SELECT customer_id, customer_name
        FROM customers
        WHERE customer_id = ?
        """,
        (customer_id,)
    ).fetchone()


def get_current_staff(conn):
    """Get logged-in staff member from Flask session."""

    staff_id = session.get("staff_id")

    if not staff_id:
        return None

    return conn.execute(
        """
        SELECT staff_id, staff_name, branch_id
        FROM staff
        WHERE staff_id = ?
        """,
        (staff_id,)
    ).fetchone()


def customer_required(function):
    """Require a valid customer ID."""

    @wraps(function)
    def wrapper(*args, **kwargs):

        conn = get_db_connection()

        try:
            customer = get_current_customer(conn)

            if not customer:
                return jsonify({
                    "error": "UNKNOWN_CUSTOMER"
                }), 401

            request.customer = customer

        finally:
            conn.close()

        return function(*args, **kwargs)

    return wrapper


# --------------------------------------------------
# BRANCH WORKING HOURS AND SLOT GENERATION
# --------------------------------------------------

def get_branch(branch_id, conn):
    return conn.execute(
        """
        SELECT *
        FROM branches
        WHERE branch_id = ?
        """,
        (branch_id,)
    ).fetchone()


def get_working_hours(branch, weekday):
    """
    Get opening and closing time for a weekday.

    working_hours format:
    {
        "Monday": {"open": "10:00", "close": "16:00"}
    }
    """

    hours = parse_json_field(branch["working_hours"])

    day_name = date(2000, 1, 3 + weekday).strftime("%A")

    day_hours = hours.get(day_name)

    if not day_hours:
        return None

    return day_hours


def generate_slots(opening_time, closing_time):
    """Generate 30-minute appointment slots."""

    slots = []

    start = datetime.strptime(opening_time, "%H:%M")
    end = datetime.strptime(closing_time, "%H:%M")

    current = start

    while current + timedelta(minutes=30) <= end:

        slots.append(current.strftime("%H:%M"))

        current += timedelta(minutes=30)

    return slots


def get_branch_slots(branch, booking_date, conn):
    """Get slot availability for a branch and date."""

    selected_date = date.fromisoformat(booking_date)

    holidays = parse_json_field(branch["holidays"])

    if booking_date in holidays:
        return []

    hours = get_working_hours(branch, selected_date.weekday())

    if not hours:
        return []

    slots = generate_slots(
        hours["open"],
        hours["close"]
    )

    results = []

    for slot in slots:

        occupied = conn.execute(
            """
            SELECT COUNT(*) AS total
            FROM bookings
            WHERE branch_id = ?
            AND booking_date = ?
            AND slot_time = ?
            AND status IN ('BOOKED', 'CHECKED_IN', 'NO_SHOW')
            """,
            (branch["branch_id"], booking_date, slot)
        ).fetchone()["total"]

        results.append({
            "slot_time": slot,
            "total_places": branch["total_counters"],
            "occupied_places": occupied,
            "free_places": max(
                0,
                branch["total_counters"] - occupied
            )
        })

    return results


# --------------------------------------------------
# BOOKING VALIDATION
# --------------------------------------------------

def validate_customer_booking_limits(
    conn,
    customer_id,
    booking_date
):

    same_day = conn.execute(
        """
        SELECT booking_id
        FROM bookings
        WHERE customer_id = ?
        AND booking_date = ?
        AND status = 'BOOKED'
        """,
        (customer_id, booking_date)
    ).fetchone()

    if same_day:
        return "ALREADY_BOOKED_THAT_DAY"

    future_bookings = conn.execute(
        """
        SELECT COUNT(*) AS total
        FROM bookings
        WHERE customer_id = ?
        AND status = 'BOOKED'
        AND (
            booking_date > ?
            OR (
                booking_date = ?
                AND slot_time > ?
            )
        )
        """,
        (
            customer_id,
            get_current_datetime().date().isoformat(),
            get_current_datetime().date().isoformat(),
            get_current_datetime().strftime("%H:%M")
        )
    ).fetchone()["total"]

    if future_bookings >= 2:
        return "TOO_MANY_BOOKINGS"

    return None


def validate_booking_datetime(
    conn,
    customer_id,
    branch_id,
    booking_date,
    slot_time,
    ignore_booking_id=None
):
    """Validate a new appointment."""

    branch = get_branch(branch_id, conn)

    if not branch:
        return "UNKNOWN_BRANCH"

    try:
        selected_date = date.fromisoformat(booking_date)
        selected_time = datetime.strptime(
            slot_time,
            "%H:%M"
        ).time()
    except (ValueError, TypeError):
        return "INVALID_SLOT"

    now = get_current_datetime()

    if selected_date < now.date():
        return "INVALID_SLOT"

    holidays = parse_json_field(branch["holidays"])

    if booking_date in holidays:
        return "BRANCH_CLOSED"

    hours = get_working_hours(
        branch,
        selected_date.weekday()
    )

    if not hours:
        return "BRANCH_CLOSED"

    valid_slots = generate_slots(
        hours["open"],
        hours["close"]
    )

    if slot_time not in valid_slots:
        return "INVALID_SLOT"

    appointment_datetime = datetime.combine(
        selected_date,
        selected_time
    )

    if appointment_datetime < now:
        return "SLOT_IN_PAST"

    if selected_date > now.date() + timedelta(days=14):
        return "TOO_FAR_AHEAD"

    if customer_id:

        query = """
            SELECT booking_id
            FROM bookings
            WHERE customer_id = ?
            AND booking_date = ?
            AND status = 'BOOKED'
        """

        params = [customer_id, booking_date]

        if ignore_booking_id:
            query += " AND booking_id != ?"
            params.append(ignore_booking_id)

        existing = conn.execute(
            query,
            params
        ).fetchone()

        if existing:
            return "ALREADY_BOOKED_THAT_DAY"

        query = """
            SELECT COUNT(*) AS total
            FROM bookings
            WHERE customer_id = ?
            AND status = 'BOOKED'
            AND (
                booking_date > ?
                OR (
                    booking_date = ?
                    AND slot_time > ?
                )
            )
        """

        params = [
            customer_id,
            now.date().isoformat(),
            now.date().isoformat(),
            now.strftime("%H:%M")
        ]

        if ignore_booking_id:
            query += " AND booking_id != ?"
            params.append(ignore_booking_id)

        count = conn.execute(
            query,
            params
        ).fetchone()["total"]

        if count >= 2:
            return "TOO_MANY_BOOKINGS"

    return None


# --------------------------------------------------
# WAITLIST MANAGEMENT
# --------------------------------------------------

def promote_waitlist(
    conn,
    branch_id,
    booking_date,
    slot_time
):
    """
    Promote the first eligible waitlisted customer
    when an appointment place becomes available.
    """

    branch = get_branch(branch_id, conn)

    if not branch:
        return

    while True:

        occupied = conn.execute(
            """
            SELECT COUNT(*) AS total
            FROM bookings
            WHERE branch_id = ?
            AND booking_date = ?
            AND slot_time = ?
            AND status IN ('BOOKED', 'CHECKED_IN', 'NO_SHOW')
            """,
            (branch_id, booking_date, slot_time)
        ).fetchone()["total"]

        if occupied >= branch["total_counters"]:
            return

        current = get_current_datetime()

        slot_datetime = datetime.combine(
            date.fromisoformat(booking_date),
            datetime.strptime(slot_time, "%H:%M").time()
        )

        if slot_datetime <= current:
            return

        waiting = conn.execute(
            """
            SELECT *
            FROM waitlist
            WHERE branch_id = ?
            AND booking_date = ?
            AND slot_time = ?
            ORDER BY position ASC
            LIMIT 1
            """,
            (branch_id, booking_date, slot_time)
        ).fetchone()

        if not waiting:
            return

        customer_id = waiting["customer_id"]

        error = validate_booking_datetime(
            conn,
            customer_id,
            branch_id,
            booking_date,
            slot_time
        )

        conn.execute(
            """
            DELETE FROM waitlist
            WHERE waitlist_id = ?
            """,
            (waiting["waitlist_id"],)
        )

        if error:
            continue

        conn.execute(
            """
            INSERT INTO bookings (
                booking_id,
                customer_id,
                branch_id,
                booking_date,
                slot_time,
                status
            )
            VALUES (?, ?, ?, ?, ?, 'BOOKED')
            """,
            (
                generate_booking_id(),
                customer_id,
                branch_id,
                booking_date,
                slot_time
            )
        )

        return


# --------------------------------------------------
# HOME PAGE AND FRONTEND ROUTES
# --------------------------------------------------

@app.route("/")
def home():
    return render_template("index.html")


@app.route("/booking")
def booking_page():
    return render_template("booking.html")


@app.route("/my-bookings")
def my_bookings_page():
    return render_template("my_bookings.html")


@app.route("/slot-dashboard")
def slot_dashboard_page():
    return render_template("slot_dashboard.html")


@app.route("/staff-login", methods=["GET", "POST"])
def staff_login():

    if request.method == "GET":

        if session.get("staff_id"):
            return redirect(url_for("staff_dashboard"))

        return render_template("staff_login.html")

    data = request.get_json(silent=True) or {}

    staff_id = data.get("staff_id")
    password = data.get("password")

    if not staff_id or not password:
        return jsonify({
            "error": "Staff ID and password are required"
        }), 400

    conn = get_db_connection()

    try:

        staff = conn.execute(
            """
            SELECT staff_id, password_hash
            FROM staff
            WHERE staff_id = ?
            """,
            (staff_id,)
        ).fetchone()

        if not staff:
            return jsonify({
                "error": "Invalid staff ID or password"
            }), 401

        if not staff["password_hash"]:
            return jsonify({
                "error": "Staff password is not configured"
            }), 401

        if not check_password_hash(
            staff["password_hash"],
            password
        ):
            return jsonify({
                "error": "Invalid staff ID or password"
            }), 401

        session.clear()
        session.permanent = True
        session["staff_id"] = staff_id

        return jsonify({
            "message": "Login successful",
            "staff_id": staff_id
        }), 200

    finally:
        conn.close()


@app.route("/staff-logout")
def staff_logout():

    session.clear()

    return redirect(url_for("staff_login"))


@app.route("/staff-dashboard")
def staff_dashboard():

    conn = get_db_connection()

    try:

        staff = get_current_staff(conn)

        if not staff:
            return redirect(url_for("staff_login"))

        branch = get_branch(
            staff["branch_id"],
            conn
        )

        return render_template(
            "staff_dashboard.html",
            staff_id=staff["staff_id"],
            branch_id=staff["branch_id"],
            branch_name=branch["branch_name"]
        )

    finally:
        conn.close()


# --------------------------------------------------
# BRANCH API
# --------------------------------------------------

@app.route("/branches", methods=["GET"])
def get_branches():

    conn = get_db_connection()

    try:

        branches = conn.execute(
            """
            SELECT branch_id, branch_name, city
            FROM branches
            ORDER BY branch_name
            """
        ).fetchall()

        return jsonify([
            dict(branch) for branch in branches
        ])

    finally:
        conn.close()


# --------------------------------------------------
# AVAILABLE SLOTS API
# --------------------------------------------------

@app.route("/available-slots", methods=["GET"])
def available_slots():

    branch_id = request.args.get("branch_id")
    booking_date = request.args.get("date")

    if not branch_id or not booking_date:
        return jsonify({
            "error": "Branch ID and date are required"
        }), 400

    conn = get_db_connection()

    try:

        branch = get_branch(branch_id, conn)

        if not branch:
            return jsonify({
                "error": "UNKNOWN_BRANCH"
            }), 404

        try:
            date.fromisoformat(booking_date)
        except ValueError:
            return jsonify({
                "error": "Invalid date format"
            }), 400

        slots = get_branch_slots(
            branch,
            booking_date,
            conn
        )

        return jsonify({
            "branch_id": branch_id,
            "date": booking_date,
            "slots": slots
        })

    finally:
        conn.close()


# --------------------------------------------------
# CUSTOMER BOOKING API
# --------------------------------------------------

@app.route("/book", methods=["POST"])
def book_appointment():

    data = request.get_json(silent=True) or {}

    customer_id = request.headers.get("X-User-Id")

    branch_id = data.get("branch_id")
    booking_date = data.get("booking_date")
    slot_time = data.get("slot_time")

    if not customer_id:
        return jsonify({
            "error": "UNKNOWN_CUSTOMER"
        }), 401

    if not branch_id:
        return jsonify({
            "error": "UNKNOWN_BRANCH"
        }), 400

    if not booking_date or not slot_time:
        return jsonify({
            "error": "INVALID_SLOT"
        }), 400

    conn = get_db_connection()

    try:

        conn.execute("BEGIN IMMEDIATE")

        customer = get_current_customer(conn)

        if not customer:
            conn.rollback()
            return jsonify({
                "error": "UNKNOWN_CUSTOMER"
            }), 404

        branch = get_branch(branch_id, conn)

        if not branch:
            conn.rollback()
            return jsonify({
                "error": "UNKNOWN_BRANCH"
            }), 404

        error = validate_booking_datetime(
            conn,
            customer_id,
            branch_id,
            booking_date,
            slot_time
        )

        if error:
            conn.rollback()
            return jsonify({
                "error": error
            }), 400

        occupied = conn.execute(
            """
            SELECT COUNT(*) AS total
            FROM bookings
            WHERE branch_id = ?
            AND booking_date = ?
            AND slot_time = ?
            AND status IN ('BOOKED', 'CHECKED_IN', 'NO_SHOW')
            """,
            (branch_id, booking_date, slot_time)
        ).fetchone()["total"]

        if occupied >= branch["total_counters"]:
            # The slot is full: add the customer to the waitlist automatically.
            # The booking validation above still applies before waitlisting.
            existing = conn.execute(
                """
                SELECT position
                FROM waitlist
                WHERE customer_id = ?
                AND branch_id = ?
                AND booking_date = ?
                AND slot_time = ?
                """,
                (customer_id, branch_id, booking_date, slot_time)
            ).fetchone()

            if existing:
                conn.rollback()
                return jsonify({
                    "error": "ALREADY_WAITLISTED",
                    "position": existing["position"]
                }), 409

            position = conn.execute(
                """
                SELECT COALESCE(MAX(position), 0) + 1 AS next_position
                FROM waitlist
                WHERE branch_id = ?
                AND booking_date = ?
                AND slot_time = ?
                """,
                (branch_id, booking_date, slot_time)
            ).fetchone()["next_position"]

            conn.execute(
                """
                INSERT INTO waitlist (
                    customer_id,
                    branch_id,
                    booking_date,
                    slot_time,
                    position
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (customer_id, branch_id, booking_date, slot_time, position)
            )

            conn.commit()

            return jsonify({
                "message": "Slot is full. You have been added to the waitlist.",
                "status": "WAITLISTED",
                "position": position
            }), 201

        booking_id = generate_booking_id()

        conn.execute(
            """
            INSERT INTO bookings (
                booking_id,
                customer_id,
                branch_id,
                booking_date,
                slot_time,
                status
            )
            VALUES (?, ?, ?, ?, ?, 'BOOKED')
            """,
            (
                booking_id,
                customer_id,
                branch_id,
                booking_date,
                slot_time
            )
        )

        conn.commit()

        return jsonify({
            "message": "Appointment booked successfully",
            "booking_id": booking_id,
            "status": "BOOKED"
        }), 201

    except sqlite3.Error as error:

        conn.rollback()

        return jsonify({
            "error": str(error)
        }), 500

    finally:
        conn.close()


# --------------------------------------------------
# JOIN WAITLIST API
# --------------------------------------------------

@app.route("/waitlist", methods=["POST"])
def join_waitlist():

    data = request.get_json(silent=True) or {}

    customer_id = request.headers.get("X-User-Id")
    branch_id = data.get("branch_id")
    booking_date = data.get("booking_date")
    slot_time = data.get("slot_time")

    if not customer_id:
        return jsonify({
            "error": "UNKNOWN_CUSTOMER"
        }), 401

    if not branch_id:
        return jsonify({
            "error": "UNKNOWN_BRANCH"
        }), 400

    if not booking_date or not slot_time:
        return jsonify({
            "error": "INVALID_SLOT"
        }), 400

    conn = get_db_connection()

    try:

        conn.execute("BEGIN IMMEDIATE")

        customer = get_current_customer(conn)

        if not customer:
            conn.rollback()
            return jsonify({
                "error": "UNKNOWN_CUSTOMER"
            }), 404

        error = validate_booking_datetime(
            conn,
            customer_id,
            branch_id,
            booking_date,
            slot_time
        )

        if error:
            conn.rollback()
            return jsonify({
                "error": error
            }), 400

        branch = get_branch(branch_id, conn)

        occupied = conn.execute(
            """
            SELECT COUNT(*) AS total
            FROM bookings
            WHERE branch_id = ?
            AND booking_date = ?
            AND slot_time = ?
            AND status IN ('BOOKED', 'CHECKED_IN', 'NO_SHOW')
            """,
            (branch_id, booking_date, slot_time)
        ).fetchone()["total"]

        if occupied < branch["total_counters"]:
            conn.rollback()
            return jsonify({
                "error": "SLOT_AVAILABLE"
            }), 400

        existing = conn.execute(
            """
            SELECT waitlist_id
            FROM waitlist
            WHERE customer_id = ?
            AND branch_id = ?
            AND booking_date = ?
            AND slot_time = ?
            """,
            (
                customer_id,
                branch_id,
                booking_date,
                slot_time
            )
        ).fetchone()

        if existing:
            conn.rollback()
            return jsonify({
                "error": "ALREADY_WAITLISTED"
            }), 400

        position = conn.execute(
            """
            SELECT COALESCE(MAX(position), 0) + 1 AS next_position
            FROM waitlist
            WHERE branch_id = ?
            AND booking_date = ?
            AND slot_time = ?
            """,
            (branch_id, booking_date, slot_time)
        ).fetchone()["next_position"]

        conn.execute(
            """
            INSERT INTO waitlist (
                customer_id,
                branch_id,
                booking_date,
                slot_time,
                position
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                customer_id,
                branch_id,
                booking_date,
                slot_time,
                position
            )
        )

        conn.commit()

        return jsonify({
            "message": "Added to waitlist successfully",
            "position": position
        }), 201

    except sqlite3.Error as error:

        conn.rollback()

        return jsonify({
            "error": str(error)
        }), 500

    finally:
        conn.close()


# --------------------------------------------------
# CUSTOMER BOOKINGS AND WAITLIST
# --------------------------------------------------

@app.route("/my-bookings-data", methods=["GET"])
def my_bookings_data():

    customer_id = request.headers.get("X-User-Id")

    if not customer_id:
        return jsonify({
            "error": "UNKNOWN_CUSTOMER"
        }), 401

    conn = get_db_connection()

    try:

        customer = get_current_customer(conn)

        if not customer:
            return jsonify({
                "error": "UNKNOWN_CUSTOMER"
            }), 404

        bookings = conn.execute(
            """
            SELECT
                b.*,
                br.branch_name,
                br.city
            FROM bookings b
            JOIN branches br
            ON b.branch_id = br.branch_id
            WHERE b.customer_id = ?
            ORDER BY b.booking_date DESC, b.slot_time DESC
            """,
            (customer_id,)
        ).fetchall()

        waiting = conn.execute(
            """
            SELECT
                w.*,
                br.branch_name
            FROM waitlist w
            JOIN branches br
            ON w.branch_id = br.branch_id
            WHERE w.customer_id = ?
            ORDER BY w.booking_date, w.slot_time
            """,
            (customer_id,)
        ).fetchall()

        return jsonify({
            "bookings": [
                dict(row) for row in bookings
            ],
            "waitlist": [
                dict(row) for row in waiting
            ]
        })

    finally:
        conn.close()


# --------------------------------------------------
# CANCEL APPOINTMENT API
# --------------------------------------------------

@app.route("/cancel", methods=["POST"])
def cancel_booking():

    data = request.get_json(silent=True) or {}

    booking_id = data.get("booking_id")
    customer_id = request.headers.get("X-User-Id")

    if not customer_id:
        return jsonify({
            "error": "UNKNOWN_CUSTOMER"
        }), 401

    if not booking_id:
        return jsonify({
            "error": "INVALID_BOOKING_ID"
        }), 400

    conn = get_db_connection()

    try:

        conn.execute("BEGIN IMMEDIATE")

        customer = get_current_customer(conn)

        if not customer:
            conn.rollback()
            return jsonify({
                "error": "UNKNOWN_CUSTOMER"
            }), 404

        booking = conn.execute(
            """
            SELECT *
            FROM bookings
            WHERE booking_id = ?
            AND customer_id = ?
            """,
            (booking_id, customer_id)
        ).fetchone()

        if not booking:
            conn.rollback()
            return jsonify({
                "error": "INVALID_BOOKING_ID"
            }), 404

        if booking["status"] != "BOOKED":
            conn.rollback()
            return jsonify({
                "error": "BOOKING_NOT_CANCELLABLE"
            }), 400

        slot_datetime = datetime.combine(
            date.fromisoformat(booking["booking_date"]),
            datetime.strptime(
                booking["slot_time"],
                "%H:%M"
            ).time()
        )

        if slot_datetime - get_current_datetime() < timedelta(hours=2):
            conn.rollback()
            return jsonify({
                "error": "CANCELLATION_TOO_LATE"
            }), 400

        conn.execute(
            """
            UPDATE bookings
            SET status = 'CANCELLED'
            WHERE booking_id = ?
            """,
            (booking_id,)
        )

        promote_waitlist(
            conn,
            booking["branch_id"],
            booking["booking_date"],
            booking["slot_time"]
        )

        conn.commit()

        return jsonify({
            "message": "Appointment cancelled successfully"
        })

    except sqlite3.Error as error:

        conn.rollback()

        return jsonify({
            "error": str(error)
        }), 500

    finally:
        conn.close()


# --------------------------------------------------
# RESCHEDULE APPOINTMENT API
# --------------------------------------------------

@app.route("/reschedule", methods=["POST"])
def reschedule_booking():

    data = request.get_json(silent=True) or {}

    booking_id = data.get("booking_id")
    new_date = data.get("new_date")
    new_time = data.get("new_time")

    customer_id = request.headers.get("X-User-Id")

    if not customer_id:
        return jsonify({
            "error": "UNKNOWN_CUSTOMER"
        }), 401

    if not booking_id:
        return jsonify({
            "error": "INVALID_BOOKING_ID"
        }), 400

    if not new_date or not new_time:
        return jsonify({
            "error": "INVALID_SLOT"
        }), 400

    conn = get_db_connection()

    try:

        conn.execute("BEGIN IMMEDIATE")

        customer = get_current_customer(conn)

        if not customer:
            conn.rollback()
            return jsonify({
                "error": "UNKNOWN_CUSTOMER"
            }), 404

        booking = conn.execute(
            """
            SELECT *
            FROM bookings
            WHERE booking_id = ?
            AND customer_id = ?
            """,
            (booking_id, customer_id)
        ).fetchone()

        if not booking:
            conn.rollback()
            return jsonify({
                "error": "INVALID_BOOKING_ID"
            }), 404

        if booking["status"] != "BOOKED":
            conn.rollback()
            return jsonify({
                "error": "BOOKING_NOT_CANCELLABLE"
            }), 400

        old_datetime = datetime.combine(
            date.fromisoformat(booking["booking_date"]),
            datetime.strptime(
                booking["slot_time"],
                "%H:%M"
            ).time()
        )

        if old_datetime - get_current_datetime() < timedelta(hours=2):
            conn.rollback()
            return jsonify({
                "error": "CANCELLATION_TOO_LATE"
            }), 400

        if (
            booking["booking_date"] == new_date
            and booking["slot_time"] == new_time
        ):
            conn.rollback()
            return jsonify({
                "error": "SAME_SLOT"
            }), 400

        error = validate_booking_datetime(
            conn,
            customer_id,
            booking["branch_id"],
            new_date,
            new_time,
            ignore_booking_id=booking_id
        )

        if error:
            conn.rollback()
            return jsonify({
                "error": error
            }), 400

        branch = get_branch(
            booking["branch_id"],
            conn
        )

        occupied = conn.execute(
            """
            SELECT COUNT(*) AS total
            FROM bookings
            WHERE branch_id = ?
            AND booking_date = ?
            AND slot_time = ?
            AND status IN ('BOOKED', 'CHECKED_IN', 'NO_SHOW')
            """,
            (
                booking["branch_id"],
                new_date,
                new_time
            )
        ).fetchone()["total"]

        if occupied >= branch["total_counters"]:
            conn.rollback()
            return jsonify({
                "error": "SLOT_FULL"
            }), 400

        conn.execute(
            """
            UPDATE bookings
            SET status = 'RESCHEDULED'
            WHERE booking_id = ?
            """,
            (booking_id,)
        )

        new_booking_id = generate_booking_id()

        conn.execute(
            """
            INSERT INTO bookings (
                booking_id,
                customer_id,
                branch_id,
                booking_date,
                slot_time,
                status
            )
            VALUES (?, ?, ?, ?, ?, 'BOOKED')
            """,
            (
                new_booking_id,
                customer_id,
                booking["branch_id"],
                new_date,
                new_time
            )
        )

        promote_waitlist(
            conn,
            booking["branch_id"],
            booking["booking_date"],
            booking["slot_time"]
        )

        conn.commit()

        return jsonify({
            "message": "Appointment rescheduled successfully",
            "new_booking_id": new_booking_id
        })

    except sqlite3.Error as error:

        conn.rollback()

        return jsonify({
            "error": str(error)
        }), 500

    finally:
        conn.close()


# --------------------------------------------------
# SLOT DASHBOARD API
# --------------------------------------------------

@app.route("/slot-view", methods=["GET"])
def slot_view():

    branch_id = request.args.get("branch_id")
    booking_date = request.args.get("date")
    slot_time = request.args.get("slot_time")

    if not branch_id or not booking_date:
        return jsonify({
            "error": "Branch ID and date are required"
        }), 400

    conn = get_db_connection()

    try:

        branch = get_branch(branch_id, conn)

        if not branch:
            return jsonify({
                "error": "UNKNOWN_BRANCH"
            }), 404

        query = """
            SELECT
                booking_id,
                customer_id,
                booking_date,
                slot_time,
                status
            FROM bookings
            WHERE branch_id = ?
            AND booking_date = ?
        """

        params = [branch_id, booking_date]

        if slot_time:
            query += " AND slot_time = ?"
            params.append(slot_time)

        bookings = conn.execute(
            query + " ORDER BY slot_time",
            params
        ).fetchall()

        waiting = conn.execute(
            """
            SELECT *
            FROM waitlist
            WHERE branch_id = ?
            AND booking_date = ?
            ORDER BY slot_time, position
            """,
            (branch_id, booking_date)
        ).fetchall()

        return jsonify({
            "branch_id": branch_id,
            "date": booking_date,
            "bookings": [
                dict(row) for row in bookings
            ],
            "waitlist": [
                dict(row) for row in waiting
            ]
        })

    finally:
        conn.close()


# --------------------------------------------------
# STAFF BOOKING API
# --------------------------------------------------

@app.route("/staff-bookings", methods=["GET"])
def staff_bookings():

    booking_date = request.args.get("date")

    if not booking_date:
        return jsonify({
            "error": "Date is required"
        }), 400

    conn = get_db_connection()

    try:

        staff = get_current_staff(conn)

        if not staff:
            return jsonify({
                "error": "STAFF_LOGIN_REQUIRED"
            }), 401

        branch_id = staff["branch_id"]

        branch = get_branch(branch_id, conn)

        bookings = conn.execute(
            """
            SELECT
                b.*,
                c.customer_name
            FROM bookings b
            JOIN customers c
            ON b.customer_id = c.customer_id
            WHERE b.branch_id = ?
            AND b.booking_date = ?
            ORDER BY b.slot_time
            """,
            (branch_id, booking_date)
        ).fetchall()

        waiting = conn.execute(
            """
            SELECT
                w.*,
                c.customer_name
            FROM waitlist w
            JOIN customers c
            ON w.customer_id = c.customer_id
            WHERE w.branch_id = ?
            AND w.booking_date = ?
            ORDER BY w.slot_time, w.position
            """,
            (branch_id, booking_date)
        ).fetchall()

        return jsonify({
            "staff_id": staff["staff_id"],
            "branch_id": branch_id,
            "branch_name": branch["branch_name"],
            "bookings": [
                dict(row) for row in bookings
            ],
            "waitlist": [
                dict(row) for row in waiting
            ]
        })

    finally:
        conn.close()


# --------------------------------------------------
# STAFF CHECK-IN API
# --------------------------------------------------

@app.route("/check-in", methods=["POST"])
def check_in_customer():

    data = request.get_json(silent=True) or {}

    booking_id = data.get("booking_id")

    if not booking_id:
        return jsonify({
            "error": "INVALID_BOOKING_ID"
        }), 400

    conn = get_db_connection()

    try:

        conn.execute("BEGIN IMMEDIATE")

        staff = get_current_staff(conn)

        if not staff:
            conn.rollback()
            return jsonify({
                "error": "STAFF_LOGIN_REQUIRED"
            }), 401

        booking = conn.execute(
            """
            SELECT *
            FROM bookings
            WHERE booking_id = ?
            AND branch_id = ?
            """,
            (booking_id, staff["branch_id"])
        ).fetchone()

        if not booking:
            conn.rollback()
            return jsonify({
                "error": "INVALID_BOOKING_ID"
            }), 404

        if booking["status"] != "BOOKED":
            conn.rollback()
            return jsonify({
                "error": "BOOKING_NOT_CHECKIN_ALLOWED"
            }), 400

        slot_datetime = datetime.combine(
            date.fromisoformat(booking["booking_date"]),
            datetime.strptime(
                booking["slot_time"],
                "%H:%M"
            ).time()
        )

        now = get_current_datetime()

        if now < slot_datetime - timedelta(minutes=15):
            conn.rollback()
            return jsonify({
                "error": "CHECKIN_TOO_EARLY"
            }), 400

        if now > slot_datetime + timedelta(minutes=10):
            conn.rollback()
            return jsonify({
                "error": "CHECKIN_WINDOW_CLOSED"
            }), 400

        conn.execute(
            """
            UPDATE bookings
            SET status = 'CHECKED_IN'
            WHERE booking_id = ?
            """,
            (booking_id,)
        )

        conn.commit()

        return jsonify({
            "message": "Customer checked in successfully",
            "status": "CHECKED_IN"
        })

    except sqlite3.Error as error:

        conn.rollback()

        return jsonify({
            "error": str(error)
        }), 500

    finally:
        conn.close()


# --------------------------------------------------
# STAFF NO-SHOW API
# --------------------------------------------------

@app.route("/no-show", methods=["POST"])
def mark_no_show():

    data = request.get_json(silent=True) or {}

    booking_id = data.get("booking_id")

    if not booking_id:
        return jsonify({
            "error": "INVALID_BOOKING_ID"
        }), 400

    conn = get_db_connection()

    try:

        conn.execute("BEGIN IMMEDIATE")

        staff = get_current_staff(conn)

        if not staff:
            conn.rollback()
            return jsonify({
                "error": "STAFF_LOGIN_REQUIRED"
            }), 401

        booking = conn.execute(
            """
            SELECT *
            FROM bookings
            WHERE booking_id = ?
            AND branch_id = ?
            """,
            (booking_id, staff["branch_id"])
        ).fetchone()

        if not booking:
            conn.rollback()
            return jsonify({
                "error": "INVALID_BOOKING_ID"
            }), 404

        if booking["status"] != "BOOKED":
            conn.rollback()
            return jsonify({
                "error": "BOOKING_NOT_NO_SHOW_ALLOWED"
            }), 400

        slot_datetime = datetime.combine(
            date.fromisoformat(booking["booking_date"]),
            datetime.strptime(
                booking["slot_time"],
                "%H:%M"
            ).time()
        )

        if get_current_datetime() <= slot_datetime + timedelta(minutes=10):
            conn.rollback()
            return jsonify({
                "error": "NO_SHOW_TOO_EARLY"
            }), 400

        conn.execute(
            """
            UPDATE bookings
            SET status = 'NO_SHOW'
            WHERE booking_id = ?
            """,
            (booking_id,)
        )

        conn.commit()

        return jsonify({
            "message": "Appointment marked as no-show",
            "status": "NO_SHOW"
        })

    except sqlite3.Error as error:

        conn.rollback()

        return jsonify({
            "error": str(error)
        }), 500

    finally:
        conn.close()


# --------------------------------------------------
# RUN APPLICATION
# --------------------------------------------------

if __name__ == "__main__":

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True
    )
