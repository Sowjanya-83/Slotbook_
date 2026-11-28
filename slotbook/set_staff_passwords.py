
from werkzeug.security import generate_password_hash
from database import get_db_connection


def set_staff_passwords():

    # Sample staff login credentials
    staff_accounts = {
        "ST1": "Staff@123",
        "ST2": "Staff@456"
    }

    conn = get_db_connection()

    try:

        for staff_id, password in staff_accounts.items():

            # Generate a secure password hash
            password_hash = generate_password_hash(password)

            # Update staff password in database
            cursor = conn.execute(
                """
                UPDATE staff
                SET password_hash = ?
                WHERE staff_id = ?
                """,
                (password_hash, staff_id)
            )

            if cursor.rowcount > 0:
                print(
                    f"Password successfully configured for {staff_id}"
                )
            else:
                print(
                    f"Staff ID {staff_id} not found in database"
                )

        conn.commit()

        print("\nStaff password setup completed!")

    except Exception as error:

        conn.rollback()

        print("Error setting staff passwords:", error)

        raise

    finally:

        conn.close()


if __name__ == "__main__":
    set_staff_passwords()
