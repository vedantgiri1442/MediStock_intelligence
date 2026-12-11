"""Relational MySQL schema (10 tables) using Flask-SQLAlchemy."""

from datetime import datetime, timezone
from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.database.mysql import db


def _utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(db.Model, UserMixin):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    full_name = db.Column(db.String(120), default="Pharmacy Owner")
    role = db.Column(db.String(20), default="admin", nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=_utc_now, nullable=False)
    updated_at = db.Column(db.DateTime, default=_utc_now, onupdate=_utc_now, nullable=False)

    def set_password(self, password: str):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    @staticmethod
    def hash_password(password: str) -> str:
        return generate_password_hash(password)

    @staticmethod
    def find_by_id(user_id):
        try:
            return db.session.get(User, int(user_id))
        except Exception:
            return None

    @staticmethod
    def find_by_username(username: str):
        if not username:
            return None
        return User.query.filter_by(username=username.strip()).first()

    @staticmethod
    def create_admin(username: str, email: str, password: str, full_name: str = "Pharmacy Admin"):
        user = User(
            username=username.strip(),
            email=email.strip().lower(),
            full_name=(full_name or "Pharmacy Admin").strip(),
            role="admin",
            password_hash=User.hash_password(password),
            is_active=True,
        )
        db.session.add(user)
        db.session.commit()
        return user


class Product(db.Model):
    __tablename__ = "products"

    id = db.Column(db.Integer, primary_key=True)
    product_code = db.Column(db.String(50), unique=True, nullable=False, index=True)
    product_name = db.Column(db.String(200), nullable=False, index=True)
    category = db.Column(db.String(100), nullable=False, default="Tablets", index=True)
    manufacturer = db.Column(db.String(200), default="")
    composition = db.Column(db.Text, default="")
    barcode = db.Column(db.String(100), unique=True, nullable=True, index=True)
    pack_size = db.Column(db.String(50), default="")
    unit = db.Column(db.String(30), default="Strips")
    image_filename = db.Column(db.String(255), default="")
    min_stock_level = db.Column(db.Integer, default=10, nullable=False)
    desired_stock = db.Column(db.Integer, nullable=True)
    stock_on_order = db.Column(db.Integer, default=0, nullable=False)
    status = db.Column(db.String(20), default="Active", nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=_utc_now, nullable=False)
    updated_at = db.Column(db.DateTime, default=_utc_now, onupdate=_utc_now, nullable=False)

    batches = db.relationship("Batch", backref="product", lazy=True, cascade="all, delete-orphan")


class Supplier(db.Model):
    __tablename__ = "suppliers"

    id = db.Column(db.Integer, primary_key=True)
    supplier_name = db.Column(db.String(200), nullable=False, index=True)
    contact_person = db.Column(db.String(100), default="")
    phone = db.Column(db.String(25), default="")
    email = db.Column(db.String(120), default="")
    address = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime, default=_utc_now, nullable=False)

    batches = db.relationship("Batch", backref="supplier", lazy=True)


class Batch(db.Model):
    __tablename__ = "batches"
    __table_args__ = (
        db.UniqueConstraint("product_id", "batch_number", name="uq_product_batch"),
    )

    id = db.Column(db.Integer, primary_key=True)
    batch_number = db.Column(db.String(50), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False, index=True)
    supplier_id = db.Column(db.Integer, db.ForeignKey("suppliers.id"), nullable=True, index=True)
    purchase_qty = db.Column(db.Integer, nullable=False)
    available_qty = db.Column(db.Integer, nullable=False)
    purchase_price = db.Column(db.Float, nullable=False)
    selling_price = db.Column(db.Float, nullable=False)
    mrp = db.Column(db.Float, nullable=False)
    mfg_date = db.Column(db.Date, nullable=True)
    expiry_date = db.Column(db.Date, nullable=False, index=True)
    status = db.Column(db.String(20), default="Active", nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=_utc_now, nullable=False)
    updated_at = db.Column(db.DateTime, default=_utc_now, onupdate=_utc_now, nullable=False)


class StockInward(db.Model):
    __tablename__ = "stock_inward"

    id = db.Column(db.Integer, primary_key=True)
    invoice_no = db.Column(db.String(50), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False, index=True)
    batch_id = db.Column(db.Integer, db.ForeignKey("batches.id"), nullable=False, index=True)
    batch_number = db.Column(db.String(50), nullable=False)
    supplier_id = db.Column(db.Integer, db.ForeignKey("suppliers.id"), nullable=True)
    quantity = db.Column(db.Integer, nullable=False)
    purchase_price = db.Column(db.Float, nullable=False)
    total_cost = db.Column(db.Float, nullable=False)
    purchase_date = db.Column(db.Date, nullable=False, index=True)
    notes = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime, default=_utc_now, nullable=False)


class StockOutward(db.Model):
    __tablename__ = "stock_outward"

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False, index=True)
    batch_id = db.Column(db.Integer, db.ForeignKey("batches.id"), nullable=False, index=True)
    batch_number = db.Column(db.String(50), nullable=False)
    outward_type = db.Column(db.String(30), nullable=False, index=True)
    quantity = db.Column(db.Integer, nullable=False)
    unit_price = db.Column(db.Float, default=0.0, nullable=False)
    outward_date = db.Column(db.Date, nullable=False, index=True)
    reason = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime, default=_utc_now, nullable=False)


class Sale(db.Model):
    __tablename__ = "sales"

    id = db.Column(db.Integer, primary_key=True)
    sale_code = db.Column(db.String(50), unique=True, nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False, index=True)
    batch_id = db.Column(db.Integer, db.ForeignKey("batches.id"), nullable=False, index=True)
    batch_number = db.Column(db.String(50), nullable=False)
    quantity_sold = db.Column(db.Integer, nullable=False)
    selling_price = db.Column(db.Float, nullable=False)
    total_amount = db.Column(db.Float, nullable=False)
    sale_date = db.Column(db.Date, nullable=False, index=True)
    customer_name = db.Column(db.String(120), default="Walk-in Customer")
    outward_id = db.Column(db.Integer, db.ForeignKey("stock_outward.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=_utc_now, nullable=False)


class StockMovement(db.Model):
    __tablename__ = "stock_movements"

    id = db.Column(db.Integer, primary_key=True)
    transaction_code = db.Column(db.String(50), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False, index=True)
    batch_id = db.Column(db.Integer, db.ForeignKey("batches.id"), nullable=False, index=True)
    batch_number = db.Column(db.String(50), nullable=False)
    movement_type = db.Column(db.String(20), nullable=False, index=True)
    quantity = db.Column(db.Integer, nullable=False)
    reference_id = db.Column(db.Integer, nullable=True)
    remarks = db.Column(db.String(255), default="")
    transaction_date = db.Column(db.Date, nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=_utc_now, nullable=False)


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    alert_type = db.Column(db.String(50), nullable=False, index=True)
    channel = db.Column(db.String(20), nullable=False, index=True)
    title = db.Column(db.String(150), nullable=False)
    message = db.Column(db.Text, nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=True)
    batch_id = db.Column(db.Integer, db.ForeignKey("batches.id"), nullable=True)
    dedup_key = db.Column(db.String(120), default="", index=True)
    status = db.Column(db.String(40), default="Pending", nullable=False)
    error_log = db.Column(db.Text, default="")
    is_read = db.Column(db.Boolean, default=False, nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=_utc_now, nullable=False, index=True)


class Settings(db.Model):
    __tablename__ = "settings"

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(50), unique=True, nullable=False, default="pharmacy_settings")
    pharmacy_name = db.Column(db.String(200), default="MediStock Pharmacy")
    owner_name = db.Column(db.String(150), default="Pharmacy Owner")
    email = db.Column(db.String(120), default="")
    mobile = db.Column(db.String(30), default="")
    address = db.Column(db.Text, default="")
    default_min_stock = db.Column(db.Integer, default=10, nullable=False)
    near_expiry_days = db.Column(db.Integer, default=30, nullable=False)
    desired_stock_multiplier = db.Column(db.Integer, default=3, nullable=False)
    enable_cmd = db.Column(db.Boolean, default=True, nullable=False)
    enable_email = db.Column(db.Boolean, default=True, nullable=False)
    enable_whatsapp = db.Column(db.Boolean, default=False, nullable=False)
    enable_sms = db.Column(db.Boolean, default=True, nullable=False)
    test_mode = db.Column(db.Boolean, default=True, nullable=False)
    alert_low_stock = db.Column(db.Boolean, default=True, nullable=False)
    alert_near_expiry = db.Column(db.Boolean, default=True, nullable=False)
    alert_expired = db.Column(db.Boolean, default=True, nullable=False)
    alert_reorder = db.Column(db.Boolean, default=True, nullable=False)
    recipient_email = db.Column(db.String(120), default="")
    recipient_whatsapp = db.Column(db.String(30), default="")
    recipient_sms = db.Column(db.String(30), default="")
    updated_at = db.Column(db.DateTime, default=_utc_now, onupdate=_utc_now, nullable=False)
