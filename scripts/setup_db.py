"""Initialize the MySQL database (`medistock_db`), create all 10 tables, and seed default settings."""

import argparse
import os
import sys

from sqlalchemy import inspect, text

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app
from app.database.mysql import (
    check_db_connection,
    create_database_if_not_exists,
    db,
    ensure_default_settings,
)


def _find_schema_mismatches():
    """Return a list of (table_name, missing_columns) if existing MySQL tables differ from models."""
    inspector = inspect(db.engine)
    existing_tables = set(inspector.get_table_names())
    mismatches = []

    for table_name, table in db.metadata.tables.items():
        if table_name not in existing_tables:
            continue
        existing_cols = {col["name"] for col in inspector.get_columns(table_name)}
        expected_cols = {col.name for col in table.columns}
        missing = sorted(expected_cols - existing_cols)
        if missing:
            mismatches.append((table_name, missing))

    return mismatches


def _recreate_all_tables():
    """Drop and recreate all tables cleanly (handles foreign key dependencies in MySQL)."""
    dialect = db.engine.dialect.name
    if dialect == "mysql":
        db.session.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
        db.session.commit()
    try:
        db.drop_all()
        db.create_all()
    finally:
        if dialect == "mysql":
            db.session.execute(text("SET FOREIGN_KEY_CHECKS = 1"))
            db.session.commit()


def main():
    parser = argparse.ArgumentParser(description="Initialize MediStock Intelligence MySQL database.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Drop and recreate all tables cleanly (useful if upgrading from an older schema).",
    )
    args = parser.parse_args()

    app = create_app()
    try:
        create_database_if_not_exists(app.config)
    except Exception as exc:
        print(f"[ERROR] Could not connect to MySQL server: {exc}")
        print("Ensure XAMPP MySQL is started on localhost:3306 and check DB_USER/DB_PASSWORD in .env.")
        sys.exit(1)

    with app.app_context():
        ok, err = check_db_connection()
        if not ok:
            print(f"[ERROR] Cannot connect to database '{app.config['DB_NAME']}': {err}")
            sys.exit(1)

        if args.reset:
            print("[INFO] Resetting all tables in MySQL...")
            _recreate_all_tables()
        else:
            mismatches = _find_schema_mismatches()
            if mismatches:
                print("[WARNING] Existing MySQL tables have an outdated schema:")
                for tbl, cols in mismatches:
                    print(f"  - Table '{tbl}' is missing columns: {', '.join(cols)}")
                answer = input("Recreate all tables cleanly now? (This clears old tables) [y/N]: ").strip().lower()
                if answer in {"y", "yes"}:
                    _recreate_all_tables()
                else:
                    print("[ABORTED] Please run 'python scripts/setup_db.py --reset' or drop 'medistock_db' in phpMyAdmin.")
                    sys.exit(1)
            else:
                db.create_all()

        ensure_default_settings(app)
        print(
            f"[OK] MySQL database '{app.config['DB_NAME']}' initialized with all 10 tables and default settings."
        )


if __name__ == "__main__":
    main()
