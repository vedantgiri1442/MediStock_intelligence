"""CLI setup script to create the initial Admin / Pharmacy Owner account in MySQL.

No production password is hardcoded; provide via ADMIN_INITIAL_PASSWORD in .env,
--password CLI flag, or interactive getpass prompt.
"""

import argparse
import getpass
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app
from app.database.mysql import check_db_connection
from app.models.models import User


def main():
    parser = argparse.ArgumentParser(description="Create initial MediStock Admin account.")
    parser.add_argument("--username", default=os.getenv("ADMIN_USERNAME", "admin"))
    parser.add_argument("--email", default=os.getenv("ADMIN_EMAIL", "admin@medistock.local"))
    parser.add_argument("--full-name", default=os.getenv("ADMIN_FULL_NAME", "Pharmacy Owner"))
    parser.add_argument("--password", default=os.getenv("ADMIN_INITIAL_PASSWORD", ""))
    args = parser.parse_args()

    app = create_app()
    with app.app_context():
        ok, err = check_db_connection()
        if not ok:
            print(f"[ERROR] MySQL is not reachable: {err}")
            print("Start MySQL Server and run 'python scripts/setup_db.py' first.")
            sys.exit(1)

        existing = User.find_by_username(args.username)
        if existing:
            print(f"[INFO] Admin user '{args.username}' already exists in MySQL.")
            return

        password = args.password
        if not password:
            password = getpass.getpass(f"Enter password for admin '{args.username}' (min 6 chars): ")
            confirm = getpass.getpass("Confirm password: ")
            if password != confirm:
                print("[ERROR] Passwords do not match.")
                sys.exit(1)

        if len(password) < 6:
            print("[ERROR] Password must be at least 6 characters long.")
            sys.exit(1)

        user = User.create_admin(
            username=args.username,
            email=args.email,
            password=password,
            full_name=args.full_name,
        )
        print(f"[OK] Admin account '{user.username}' created successfully (ID: {user.id}).")


if __name__ == "__main__":
    main()
