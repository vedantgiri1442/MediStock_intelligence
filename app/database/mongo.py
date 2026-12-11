"""MongoDB connection, index initialization, and health check helpers."""

from datetime import datetime, timezone
from flask import current_app
from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.errors import PyMongoError


def init_mongo(app):
    """Initialize MongoClient (or mongomock for tests) and attach db to app.extensions."""
    use_mock = app.config.get("USE_MONGOMOCK", False)
    if use_mock:
        import mongomock

        client = mongomock.MongoClient()
    else:
        mongo_uri = app.config.get("MONGO_URI", "mongodb://localhost:27017/")
        client = MongoClient(mongo_uri, serverSelectionTimeoutMS=3000)

    db_name = app.config.get("MONGO_DB_NAME", "medistock_db")
    db = client[db_name]

    app.extensions["mongo_client"] = client
    app.extensions["mongo_db"] = db

    # Ensure indexes & default settings on startup if database is reachable
    try:
        if not use_mock:
            client.admin.command("ping")
        ensure_indexes(db)
        ensure_default_settings(db, app.config)
        app.extensions["mongo_connected"] = True
    except PyMongoError:
        app.extensions["mongo_connected"] = False

    return db


def get_db():
    """Return the active PyMongo database instance from Flask current_app."""
    return current_app.extensions["mongo_db"]


def check_db_connection(db=None):
    """Verify MongoDB server reachability. Returns (is_ok, error_message)."""
    try:
        if current_app.config.get("USE_MONGOMOCK", False):
            return True, None
        client = current_app.extensions["mongo_client"]
        client.admin.command("ping")
        return True, None
    except Exception as exc:
        return False, str(exc)


def ensure_indexes(db):
    """Create indexes required for fast search, uniqueness, and reporting."""
    # 1. users
    db.users.create_index([("username", ASCENDING)], unique=True)
    db.users.create_index([("email", ASCENDING)], unique=True)

    # 2. products
    db.products.create_index([("product_code", ASCENDING)], unique=True)
    db.products.create_index([("barcode", ASCENDING)], unique=True, sparse=True)
    db.products.create_index([("product_name", ASCENDING)])
    db.products.create_index([("category", ASCENDING)])

    # 3. batches
    db.batches.create_index(
        [("product_id", ASCENDING), ("batch_number", ASCENDING)], unique=True
    )
    db.batches.create_index([("batch_number", ASCENDING)])
    db.batches.create_index([("expiry_date", ASCENDING)])
    db.batches.create_index([("status", ASCENDING)])

    # 4. suppliers
    db.suppliers.create_index([("supplier_name", ASCENDING)])

    # 5. stock_inward
    db.stock_inward.create_index([("product_id", ASCENDING)])
    db.stock_inward.create_index([("batch_id", ASCENDING)])
    db.stock_inward.create_index([("purchase_date", DESCENDING)])

    # 6. stock_outward
    db.stock_outward.create_index([("product_id", ASCENDING)])
    db.stock_outward.create_index([("batch_id", ASCENDING)])
    db.stock_outward.create_index([("outward_date", DESCENDING)])
    db.stock_outward.create_index([("outward_type", ASCENDING)])

    # 7. sales
    db.sales.create_index([("sale_code", ASCENDING)], unique=True)
    db.sales.create_index([("product_id", ASCENDING)])
    db.sales.create_index([("batch_id", ASCENDING)])
    db.sales.create_index([("sale_date", DESCENDING)])

    # 8. stock_movements
    db.stock_movements.create_index([("transaction_code", ASCENDING)])
    db.stock_movements.create_index([("product_id", ASCENDING)])
    db.stock_movements.create_index([("batch_id", ASCENDING)])
    db.stock_movements.create_index([("transaction_date", DESCENDING)])

    # 9. notifications
    db.notifications.create_index([("created_at", DESCENDING)])
    db.notifications.create_index([("is_read", ASCENDING)])
    db.notifications.create_index([("dedup_key", ASCENDING)])

    # 10. settings
    db.settings.create_index([("key", ASCENDING)], unique=True)


def ensure_default_settings(db, config):
    """Create the default pharmacy settings document if missing."""
    existing = db.settings.find_one({"key": "pharmacy_settings"})
    if existing:
        return existing

    doc = {
        "key": "pharmacy_settings",
        "pharmacy_name": "MediStock Pharmacy",
        "owner_name": "Pharmacy Owner",
        "email": config.get("ALERT_RECIPIENT_EMAIL", "owner@pharmacy.local"),
        "mobile": config.get("ALERT_RECIPIENT_SMS", "+919999999999"),
        "address": "Main Market Road, City Center",
        "default_min_stock": int(config.get("DEFAULT_MIN_STOCK_LEVEL", 10)),
        "near_expiry_days": int(config.get("DEFAULT_NEAR_EXPIRY_DAYS", 30)),
        "desired_stock_multiplier": int(
            config.get("DEFAULT_DESIRED_STOCK_MULTIPLIER", 3)
        ),
        "enable_cmd": True,
        "enable_email": False,
        "enable_whatsapp": False,
        "enable_sms": False,
        "test_mode": bool(config.get("NOTIFICATION_TEST_MODE", True)),
        "alert_low_stock": True,
        "alert_near_expiry": True,
        "alert_expired": True,
        "alert_reorder": True,
        "recipient_email": config.get("ALERT_RECIPIENT_EMAIL", ""),
        "recipient_whatsapp": config.get("ALERT_RECIPIENT_WHATSAPP", ""),
        "recipient_sms": config.get("ALERT_RECIPIENT_SMS", ""),
        "updated_at": datetime.now(timezone.utc).replace(tzinfo=None),
    }
    db.settings.insert_one(doc)
    return doc
