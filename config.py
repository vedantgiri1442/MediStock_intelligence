"""Application configuration loaded from environment variables (MySQL backend)."""

import os
from pathlib import Path
from urllib.parse import quote_plus
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=False)


def _as_bool(value: str, default: bool = False) -> bool:
    if value is None:
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _build_mysql_uri() -> str:
    explicit = os.getenv("SQLALCHEMY_DATABASE_URI", "").strip()
    if explicit:
        return explicit
    user = quote_plus(os.getenv("DB_USER", "root"))
    password = quote_plus(os.getenv("DB_PASSWORD", ""))
    host = os.getenv("DB_HOST", "localhost")
    port = os.getenv("DB_PORT", "3306")
    db_name = os.getenv("DB_NAME", "medistock_db")
    auth = f"{user}:{password}" if password else user
    return f"mysql+pymysql://{auth}@{host}:{port}/{db_name}?charset=utf8mb4"


class Config:
    """Base Flask & MediStock MySQL configuration."""

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-me-in-env")

    # MySQL / SQLAlchemy
    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_PORT = int(os.getenv("DB_PORT", 3306))
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    DB_NAME = os.getenv("DB_NAME", "medistock_db")
    SQLALCHEMY_DATABASE_URI = _build_mysql_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    # Uploads & Reports
    UPLOAD_FOLDER = str(BASE_DIR / "app" / "uploads")
    PRODUCT_UPLOAD_FOLDER = str(BASE_DIR / "app" / "uploads" / "products")
    OCR_UPLOAD_FOLDER = str(BASE_DIR / "app" / "uploads" / "ocr")
    BARCODE_IMAGES_FOLDER = str(BASE_DIR / "product_barcode_images")
    REPORTS_FOLDER = str(BASE_DIR / "reports")
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB upload limit
    ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

    # OCR
    TESSERACT_CMD = os.getenv(
        "TESSERACT_CMD", r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    )

    # Inventory defaults
    DEFAULT_MIN_STOCK_LEVEL = int(os.getenv("DEFAULT_MIN_STOCK_LEVEL", 10))
    DEFAULT_NEAR_EXPIRY_DAYS = int(os.getenv("DEFAULT_NEAR_EXPIRY_DAYS", 30))
    DEFAULT_DESIRED_STOCK_MULTIPLIER = int(
        os.getenv("DEFAULT_DESIRED_STOCK_MULTIPLIER", 3)
    )

    # Notification defaults
    NOTIFICATION_TEST_MODE = _as_bool(os.getenv("NOTIFICATION_TEST_MODE"), True)

    MAIL_SERVER = os.getenv("MAIL_SERVER", "smtp.gmail.com")
    MAIL_PORT = int(os.getenv("MAIL_PORT", 587))
    MAIL_USE_TLS = _as_bool(os.getenv("MAIL_USE_TLS"), True)
    MAIL_USERNAME = os.getenv("MAIL_USERNAME", "")
    MAIL_PASSWORD = os.getenv("MAIL_PASSWORD", "")
    MAIL_FROM = os.getenv("MAIL_FROM", "")
    ALERT_RECIPIENT_EMAIL = os.getenv("ALERT_RECIPIENT_EMAIL", "")

    WHATSAPP_API_URL = os.getenv("WHATSAPP_API_URL", "https://graph.facebook.com/v19.0")
    WHATSAPP_PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
    WHATSAPP_ACCESS_TOKEN = os.getenv("WHATSAPP_ACCESS_TOKEN", "")
    ALERT_RECIPIENT_WHATSAPP = os.getenv("ALERT_RECIPIENT_WHATSAPP", "")

    SMS_PROVIDER_URL = os.getenv("SMS_PROVIDER_URL", "")
    SMS_API_KEY = os.getenv("SMS_API_KEY", "")
    SMS_SENDER_ID = os.getenv("SMS_SENDER_ID", "MEDSTK")
    ALERT_RECIPIENT_SMS = os.getenv("ALERT_RECIPIENT_SMS", "")


class TestConfig(Config):
    """Isolated SQLite in-memory configuration for fast pytest verification."""

    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_ENGINE_OPTIONS = {}
    NOTIFICATION_TEST_MODE = True
    WTF_CSRF_ENABLED = False
    BARCODE_IMAGES_FOLDER = str(Path(os.getenv("TEMP", "/tmp")) / "medistock_test_barcodes")
