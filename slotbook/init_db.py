
import json
import os

from database import get_db_connection


# --------------------------------------------------
# DATA FILE PATHS
# --------------------------------------------------

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DATA_DIR = os.path.join(BASE_DIR, "data")


def load_json(filename):
    """Load sample data from a JSON file."""

    file_path = os.path.join(DATA_DIR, filename)

    if not os.path.exists(file_path):
        raise FileNotFoundError(
            f"Data file not found: {file_path}"
        )

    with open(file_path, "r", encoding="utf-8") as file:
        return json.load(file)


# --------------------------------------------------
# CREATE DATABASE TABLES
# --------------------------------------------------

def create_tables(conn):

    conn.executescript("""

        CREATE TABLE IF NOT EXISTS branches (
            branch_id TEXT PRIMARY KEY,
            branch_name TEXT NOT NULL,
            city TEXT NOT NULL,
            total_counters INTEGER NOT NULL,
            working_hours TEXT NOT NULL,
            holidays TEXT DEFAULT '[]'
        );


        CREATE TABLE IF NOT EXISTS customers (
            customer_id TEXT PRIMARY KEY,
            customer_name TEXT NOT NULL
        );


        CREATE TABLE IF NOT EXISTS staff (
            staff_id TEXT PRIMARY KEY,
            staff_name TEXT NOT NULL,
            branch_id TEXT NOT NULL,
            password_hash TEXT,
            FOREIGN KEY (branch_id)
                REFERENCES branches(branch_id)
        );


        CREATE TABLE IF NOT EXISTS bookings (
            booking_id TEXT PRIMARY KEY,
            customer_id TEXT NOT NULL,
            branch_id TEXT NOT NULL,
            booking_date TEXT NOT NULL,
            slot_time TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'BOOKED',

            FOREIGN KEY (customer_id)
                REFERENCES customers(customer_id),

            FOREIGN KEY (branch_id)
                REFERENCES branches(branch_id),

            CHECK (
                status IN (
                    'BOOKED',
                    'CHECKED_IN',
                    'NO_SHOW',
                    'CANCELLED',
                    'RESCHEDULED'
                )
            )
        );


        CREATE TABLE IF NOT EXISTS waitlist (
            waitlist_id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id TEXT NOT NULL,
            branch_id TEXT NOT NULL,
            booking_date TEXT NOT NULL,
            slot_time TEXT NOT NULL,
            position INTEGER NOT NULL,

            FOREIGN KEY (customer_id)
                REFERENCES customers(customer_id),

            FOREIGN KEY (branch_id)
                REFERENCES branches(branch_id),

            UNIQUE (
                customer_id,
                branch_id,
                booking_date,
                slot_time
            )
        );


        CREATE INDEX IF NOT EXISTS idx_bookings_slot
        ON bookings (
            branch_id,
            booking_date,
            slot_time,
            status
        );


        CREATE INDEX IF NOT EXISTS idx_customer_bookings
        ON bookings (
            customer_id,
            booking_date,
            status
        );


        CREATE INDEX IF NOT EXISTS idx_waitlist_slot
        ON waitlist (
            branch_id,
            booking_date,
            slot_time,
            position
        );

    """)

    print("All five database tables created successfully!")


# --------------------------------------------------
# IMPORT BRANCH DATA
# --------------------------------------------------

def import_branches(conn):

    branches = load_json("branches.json")

    for branch in branches:

        conn.execute(
            """
            INSERT OR IGNORE INTO branches (
                branch_id,
                branch_name,
                city,
                total_counters,
                working_hours,
                holidays
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                branch["branch_id"],
                branch["branch_name"],
                branch["city"],
                branch["total_counters"],
                json.dumps(branch["working_hours"]),
                json.dumps(branch.get("holidays", []))
            )
        )

    print("Branch sample data imported successfully!")


# --------------------------------------------------
# IMPORT CUSTOMER DATA
# --------------------------------------------------

def import_customers(conn):

    customers = load_json("customers.json")

    for customer in customers:

        conn.execute(
            """
            INSERT OR IGNORE INTO customers (
                customer_id,
                customer_name
            )
            VALUES (?, ?)
            """,
            (
                customer["customer_id"],
                customer["customer_name"]
            )
        )

    print("Customer sample data imported successfully!")


# --------------------------------------------------
# IMPORT STAFF DATA
# --------------------------------------------------

def import_staff(conn):

    staff_members = load_json("staff.json")

    for staff in staff_members:

        conn.execute(
            """
            INSERT OR IGNORE INTO staff (
                staff_id,
                staff_name,
                branch_id,
                password_hash
            )
            VALUES (?, ?, ?, NULL)
            """,
            (
                staff["staff_id"],
                staff["staff_name"],
                staff["branch_id"]
            )
        )

    print("Staff sample data imported successfully!")


# --------------------------------------------------
# DISPLAY DATABASE RECORDS
# --------------------------------------------------

def display_records(conn):

    tables = [
        "branches",
        "customers",
        "staff",
        "bookings",
        "waitlist"
    ]

    for table in tables:

        result = conn.execute(
            f"SELECT COUNT(*) AS total FROM {table}"
        ).fetchone()

        print(f"{table.upper()}: {result['total']} records")


# --------------------------------------------------
# MAIN DATABASE INITIALIZATION
# --------------------------------------------------

def initialize_database():

    conn = get_db_connection()

    try:

        create_tables(conn)

        import_branches(conn)

        import_customers(conn)

        import_staff(conn)

        conn.commit()

        print("\nDatabase initialized successfully!")

        display_records(conn)

    except Exception as error:

        conn.rollback()

        print("Database initialization failed:", error)

        raise

    finally:

        conn.close()


# --------------------------------------------------
# EXECUTE SCRIPT
# --------------------------------------------------

if __name__ == "__main__":

    initialize_database()
