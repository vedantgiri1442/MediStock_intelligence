"""Core inventory, FEFO sales, expiry classification, and reorder calculation logic (MySQL/SQLAlchemy)."""

from datetime import date
from sqlalchemy import func

from app.database.mysql import db
from app.models.models import Batch, Product, Sale, Settings, StockInward, StockMovement, StockOutward
from app.utils.helpers import generate_code, today_date, utc_now


def get_settings() -> Settings:
    """Fetch the singleton pharmacy settings row, or return an unsaved default instance."""
    row = Settings.query.filter_by(key="pharmacy_settings").first()
    if row:
        return row
    return Settings(
        key="pharmacy_settings",
        pharmacy_name="MediStock Pharmacy",
        owner_name="Pharmacy Owner",
        default_min_stock=10,
        near_expiry_days=30,
        desired_stock_multiplier=3,
        enable_cmd=True,
        enable_email=True,
        enable_whatsapp=False,
        enable_sms=True,
        test_mode=True,
        alert_low_stock=True,
        alert_near_expiry=True,
        alert_expired=True,
        alert_reorder=True,
    )


def classify_batch_expiry(batch, near_days: int = 30, today: date = None) -> dict:
    """Return expiry status label, days remaining, and Bootstrap badge color."""
    today = today or today_date()
    exp = batch.expiry_date if hasattr(batch, "expiry_date") else batch.get("expiry_date")
    if not exp:
        return {"status": "Unknown", "days_left": None, "badge": "secondary", "bucket": "unknown"}

    days_left = (exp - today).days

    if days_left < 0:
        return {"status": "Expired", "days_left": days_left, "badge": "danger", "bucket": "expired"}
    if days_left <= 30:
        return {"status": "Expiring in <=30 Days", "days_left": days_left, "badge": "warning", "bucket": "30"}
    if days_left <= 60:
        return {"status": "Expiring in <=60 Days", "days_left": days_left, "badge": "info", "bucket": "60"}
    if days_left <= max(90, near_days):
        return {"status": "Expiring in <=90 Days", "days_left": days_left, "badge": "primary", "bucket": "90"}
    return {"status": "Safe", "days_left": days_left, "badge": "success", "bucket": "safe"}


def is_batch_sellable(batch: Batch, today: date = None) -> tuple[bool, str]:
    """Validate whether a batch is allowed to be sold (Active, in stock, non-expired)."""
    today = today or today_date()
    if not batch:
        return False, "Batch not found."
    if batch.status == "Quarantined":
        return False, f"Batch {batch.batch_number} is Quarantined and cannot be sold."
    if batch.status == "Expired":
        return False, f"Batch {batch.batch_number} is marked Expired and cannot be sold."
    if batch.status != "Active":
        return False, f"Batch {batch.batch_number} is {batch.status} and unavailable for sale."
    if batch.expiry_date and batch.expiry_date < today:
        return False, f"Batch {batch.batch_number} expired on {batch.expiry_date.strftime('%Y-%m-%d')} and cannot be sold."
    if int(batch.available_qty or 0) <= 0:
        return False, f"Batch {batch.batch_number} has 0 available quantity."
    return True, ""


def get_usable_stock_map(today: date = None) -> dict:
    """Return {product_id: total_usable_qty} excluding expired/quarantined batches."""
    today = today or today_date()
    rows = (
        db.session.query(Batch.product_id, func.coalesce(func.sum(Batch.available_qty), 0))
        .filter(
            Batch.status == "Active",
            Batch.available_qty > 0,
            Batch.expiry_date >= today,
        )
        .group_by(Batch.product_id)
        .all()
    )
    return {pid: int(qty) for pid, qty in rows}


def get_total_stock_map() -> dict:
    """Return {product_id: total_qty} across all batches with qty > 0."""
    rows = (
        db.session.query(Batch.product_id, func.coalesce(func.sum(Batch.available_qty), 0))
        .filter(Batch.available_qty > 0)
        .group_by(Batch.product_id)
        .all()
    )
    return {pid: int(qty) for pid, qty in rows}


def get_fefo_batches(product_id: int, today: date = None) -> list:
    """Return sellable batches ordered by First Expiry, First Out (FEFO)."""
    today = today or today_date()
    return (
        Batch.query.filter(
            Batch.product_id == product_id,
            Batch.status == "Active",
            Batch.available_qty > 0,
            Batch.expiry_date >= today,
        )
        .order_by(Batch.expiry_date.asc())
        .all()
    )


def calculate_reorder_list(settings: Settings = None) -> list:
    """Compute low-stock products and suggested reorder quantities.

    Formula:
        Reorder Quantity = Desired Target Stock - Current Usable Stock - Stock Already on Order
    """
    settings = settings or get_settings()
    multiplier = max(1, int(settings.desired_stock_multiplier or 3))
    default_min = max(1, int(settings.default_min_stock or 10))
    usable_map = get_usable_stock_map()

    products = Product.query.filter_by(status="Active").order_by(Product.product_name.asc()).all()
    suggestions = []

    for prod in products:
        min_level = int(prod.min_stock_level if prod.min_stock_level is not None else default_min)
        usable_stock = usable_map.get(prod.id, 0)
        desired_target = int(prod.desired_stock or (min_level * multiplier))
        on_order = int(prod.stock_on_order or 0)

        if usable_stock <= min_level:
            reorder_qty = max(0, desired_target - usable_stock - on_order)
            if usable_stock == 0:
                action = "Urgent Reorder (Out of Stock)"
                priority = "danger"
            elif usable_stock < min_level:
                action = "Reorder Now (Below Minimum)"
                priority = "warning"
            else:
                action = "Plan Reorder (At Minimum Level)"
                priority = "info"

            suggestions.append(
                {
                    "product_id": prod.id,
                    "product_code": prod.product_code,
                    "product_name": prod.product_name,
                    "category": prod.category or "General",
                    "unit": prod.unit or "Units",
                    "usable_stock": usable_stock,
                    "min_stock_level": min_level,
                    "desired_target_stock": desired_target,
                    "stock_on_order": on_order,
                    "reorder_qty": reorder_qty,
                    "suggested_action": action,
                    "priority": priority,
                }
            )

    return suggestions


def record_stock_inward(
    product_id: int,
    batch_number: str,
    supplier_id,
    quantity: int,
    purchase_price: float,
    mrp: float,
    selling_price: float,
    mfg_date,
    expiry_date: date,
    purchase_date: date,
    invoice_no: str = "",
    notes: str = "",
) -> dict:
    """Create or top-up a batch and log StockInward + StockMovement in MySQL."""
    today = today_date()
    batch_status = "Expired" if expiry_date < today else "Active"

    existing_batch = Batch.query.filter_by(
        product_id=product_id, batch_number=batch_number
    ).first()

    if existing_batch:
        existing_batch.purchase_qty += quantity
        existing_batch.available_qty += quantity
        existing_batch.supplier_id = supplier_id
        existing_batch.purchase_price = purchase_price
        existing_batch.selling_price = selling_price
        existing_batch.mrp = mrp
        existing_batch.mfg_date = mfg_date
        existing_batch.expiry_date = expiry_date
        existing_batch.status = batch_status
        existing_batch.updated_at = utc_now()
        batch = existing_batch
    else:
        batch = Batch(
            batch_number=batch_number,
            product_id=product_id,
            supplier_id=supplier_id,
            purchase_qty=quantity,
            available_qty=quantity,
            purchase_price=purchase_price,
            selling_price=selling_price,
            mrp=mrp,
            mfg_date=mfg_date,
            expiry_date=expiry_date,
            status=batch_status,
        )
        db.session.add(batch)

    db.session.flush()

    inv_no = invoice_no or generate_code("INV")
    total_cost = round(quantity * purchase_price, 2)
    inward = StockInward(
        invoice_no=inv_no,
        product_id=product_id,
        batch_id=batch.id,
        batch_number=batch_number,
        supplier_id=supplier_id,
        quantity=quantity,
        purchase_price=purchase_price,
        total_cost=total_cost,
        purchase_date=purchase_date,
        notes=notes,
    )
    db.session.add(inward)
    db.session.flush()

    txn_code = generate_code("INW")
    db.session.add(
        StockMovement(
            transaction_code=txn_code,
            product_id=product_id,
            batch_id=batch.id,
            batch_number=batch_number,
            movement_type="INWARD",
            quantity=quantity,
            reference_id=inward.id,
            remarks=notes or f"Stock inward ({inv_no})",
            transaction_date=purchase_date,
        )
    )
    db.session.commit()
    return {"batch_id": batch.id, "inward_id": inward.id, "transaction_code": txn_code}


def record_stock_outward(
    product_id: int,
    batch_id: int,
    outward_type: str,
    quantity: int,
    outward_date: date,
    unit_price: float = None,
    reason: str = "",
    customer_name: str = "Walk-in Customer",
) -> dict:
    """Deduct stock safely with atomic conditional UPDATE and log outward + movement (+ sale if Sold)."""
    allowed_types = {"Sold", "Damaged", "Expired", "Adjustment"}
    if outward_type not in allowed_types:
        raise ValueError(f"Invalid outward type: {outward_type}")

    batch = Batch.query.filter_by(id=batch_id, product_id=product_id).first()
    if not batch:
        raise ValueError("Selected batch does not belong to the chosen product.")

    if outward_type == "Sold":
        ok, err = is_batch_sellable(batch)
        if not ok:
            raise ValueError(err)

    if quantity <= 0:
        raise ValueError("Quantity must be greater than zero.")
    if quantity > int(batch.available_qty):
        raise ValueError(
            f"Insufficient stock in batch {batch.batch_number}. Available: {batch.available_qty}, Requested: {quantity}."
        )

    # Atomic conditional update preventing negative stock
    updated_rows = (
        db.session.query(Batch)
        .filter(Batch.id == batch_id, Batch.available_qty >= quantity)
        .update(
            {
                Batch.available_qty: Batch.available_qty - quantity,
                Batch.updated_at: utc_now(),
            },
            synchronize_session=False,
        )
    )
    if updated_rows == 0:
        db.session.rollback()
        raise ValueError("Stock update conflict: insufficient batch quantity.")

    db.session.expire(batch)

    if outward_type == "Sold":
        selling_price = float(
            unit_price if unit_price is not None else batch.selling_price
        )
    else:
        selling_price = float(unit_price or 0.0)

    outward = StockOutward(
        product_id=product_id,
        batch_id=batch_id,
        batch_number=batch.batch_number,
        outward_type=outward_type,
        quantity=quantity,
        unit_price=selling_price,
        outward_date=outward_date,
        reason=reason or outward_type,
    )
    db.session.add(outward)
    db.session.flush()

    sale_id = None
    sale_code = None
    if outward_type == "Sold":
        sale_code = generate_code("SAL")
        sale = Sale(
            sale_code=sale_code,
            product_id=product_id,
            batch_id=batch_id,
            batch_number=batch.batch_number,
            quantity_sold=quantity,
            selling_price=selling_price,
            total_amount=round(quantity * selling_price, 2),
            sale_date=outward_date,
            customer_name=customer_name or "Walk-in Customer",
            outward_id=outward.id,
        )
        db.session.add(sale)
        db.session.flush()
        sale_id = sale.id

    movement_map = {
        "Sold": "SALE",
        "Damaged": "DAMAGED",
        "Expired": "EXPIRED",
        "Adjustment": "ADJUSTMENT",
    }
    txn_code = generate_code("OUT")
    db.session.add(
        StockMovement(
            transaction_code=txn_code,
            product_id=product_id,
            batch_id=batch_id,
            batch_number=batch.batch_number,
            movement_type=movement_map[outward_type],
            quantity=-quantity,
            reference_id=sale_id or outward.id,
            remarks=reason or (f"Sale {sale_code}" if sale_code else outward_type),
            transaction_date=outward_date,
        )
    )

    if outward_type == "Expired" and batch.expiry_date < today_date():
        batch.status = "Expired"

    db.session.commit()
    return {
        "outward_id": outward.id,
        "sale_id": sale_id,
        "sale_code": sale_code,
        "transaction_code": txn_code,
    }


def record_fefo_sale(
    product_id: int,
    quantity: int,
    sale_date: date,
    selling_price: float = None,
    batch_id: int = None,
    customer_name: str = "Walk-in Customer",
) -> list:
    """Record a sale using either an explicit sellable batch or automatic FEFO allocation."""
    if quantity <= 0:
        raise ValueError("Sold quantity must be greater than zero.")

    if batch_id is not None:
        res = record_stock_outward(
            product_id=product_id,
            batch_id=batch_id,
            outward_type="Sold",
            quantity=quantity,
            outward_date=sale_date,
            unit_price=selling_price,
            reason=f"Direct sale to {customer_name or 'Walk-in Customer'}",
            customer_name=customer_name,
        )
        return [res]

    sellable = get_fefo_batches(product_id)
    total_usable = sum(int(b.available_qty) for b in sellable)
    if total_usable < quantity:
        raise ValueError(
            f"Insufficient usable (non-expired) stock for FEFO sale. Usable: {total_usable}, Requested: {quantity}."
        )

    remaining = quantity
    results = []
    for batch in sellable:
        if remaining <= 0:
            break
        take = min(remaining, int(batch.available_qty))
        price = selling_price if selling_price is not None else float(batch.selling_price)
        res = record_stock_outward(
            product_id=product_id,
            batch_id=batch.id,
            outward_type="Sold",
            quantity=take,
            outward_date=sale_date,
            unit_price=price,
            reason=f"FEFO sale to {customer_name or 'Walk-in Customer'}",
            customer_name=customer_name,
        )
        results.append(res)
        remaining -= take

    return results
