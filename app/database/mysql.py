"""MySQL / SQLAlchemy initialization, database bootstrap, and health check."""

import pymysql
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text

db = SQLAlchemy()


def create_database_if_not_exists(config: dict):
    """Connect to MySQL server and create the target database if it does not exist."""
    db_name = config.get("DB_NAME", "medistock_db")
    conn = pymysql.connect(
        host=config.get("DB_HOST", "localhost"),
        port=int(config.get("DB_PORT", 3306)),
        user=config.get("DB_USER", "root"),
        password=config.get("DB_PASSWORD", ""),
        charset="utf8mb4",
        autocommit=True,
    )
    try:
        with conn.cursor() as cur:
            cur.execute(
                f"CREATE DATABASE IF NOT EXISTS `{db_name}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
            )
    finally:
        conn.close()


def ensure_default_settings(app):
    """Insert the default pharmacy settings row if missing."""
    from app.models.models import Settings

    existing = Settings.query.filter_by(key="pharmacy_settings").first()
    if existing:
        return existing

    doc = Settings(
        key="pharmacy_settings",
        pharmacy_name="MediStock Pharmacy",
        owner_name="Pharmacy Owner",
        email=app.config.get("ALERT_RECIPIENT_EMAIL", "owner@pharmacy.local"),
        mobile=app.config.get("ALERT_RECIPIENT_SMS", "+919999999999"),
        address="Main Market Road, City Center",
        default_min_stock=int(app.config.get("DEFAULT_MIN_STOCK_LEVEL", 10)),
        near_expiry_days=int(app.config.get("DEFAULT_NEAR_EXPIRY_DAYS", 30)),
        desired_stock_multiplier=int(
            app.config.get("DEFAULT_DESIRED_STOCK_MULTIPLIER", 3)
        ),
        enable_cmd=True,
        enable_email=True,
        enable_whatsapp=False,
        enable_sms=True,
        test_mode=bool(app.config.get("NOTIFICATION_TEST_MODE", True)),
        alert_low_stock=True,
        alert_near_expiry=True,
        alert_expired=True,
        alert_reorder=True,
        recipient_email=app.config.get("ALERT_RECIPIENT_EMAIL", ""),
        recipient_whatsapp=app.config.get("ALERT_RECIPIENT_WHATSAPP", ""),
        recipient_sms=app.config.get("ALERT_RECIPIENT_SMS", ""),
    )
    db.session.add(doc)
    db.session.commit()
    return doc


def init_db(app):
    """Bind SQLAlchemy to Flask app and create tables if the DB is reachable."""
    db.init_app(app)
    with app.app_context():
        try:
            db.session.execute(text("SELECT 1"))
            db.create_all()
            ensure_default_settings(app)
            app.extensions["mysql_connected"] = True
        except Exception:
            app.extensions["mysql_connected"] = False


def check_db_connection():
    """Return (is_ok, error_message) for the active SQLAlchemy database."""
    try:
        db.session.execute(text("SELECT 1"))
        return True, None
    except Exception as exc:
        return False, str(exc)
