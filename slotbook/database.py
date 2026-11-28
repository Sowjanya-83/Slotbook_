
import sqlite3
import os


# Database file name
DATABASE_NAME = "slotbook.db"


def get_db_connection():
    """
    Creates and returns a SQLite database connection.
    """

    # Use a separate database when running automated tests
    db_path = os.environ.get(
        "SLOTBOOK_TEST_DB",
        DATABASE_NAME
    )

    # Establish database connection
    conn = sqlite3.connect(
        db_path,
        timeout=30
    )

    # Return database rows as dictionary-like objects
    conn.row_factory = sqlite3.Row

    # Enable foreign key constraints
    conn.execute("PRAGMA foreign_keys = ON")

    return conn
