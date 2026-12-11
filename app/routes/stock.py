"""Stock management routes: Inward, Outward, Adjustment, History, and Suppliers (MySQL)."""

from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, url_for
from flask_login import login_required

from app.database.mysql import db
from app.models.models import Batch, Product, StockInward, StockMovement, StockOutward, Supplier
from app.notifications.manager import trigger_auto_alerts
from app.services.inventory_service import (
    is_batch_sellable,
    record_stock_inward,
    record_stock_outward,
)
from app.utils.helpers import format_date, today_date, to_int_id
from app.utils.validators import (
    clean_str,
    parse_date_value,
    parse_non_negative_float,
    parse_positive_int,
)

stock_bp = Blueprint("stock", __name__, url_prefix="/stock")


@stock_bp.route("/inward", methods=["GET", "POST"])
@login_required
def inward():
    products = Product.query.filter_by(status="Active").order_by(Product.product_name.asc()).all()
    suppliers = Supplier.query.order_by(Supplier.supplier_name.asc()).all()

    if request.method == "POST":
        try:
            product_id = to_int_id(request.form.get("product_id"))
            if not product_id or not db.session.get(Product, product_id):
                raise ValueError("Please select a valid product.")

            batch_number = clean_str(request.form.get("batch_number"), 50).upper()
            if not batch_number:
                raise ValueError("Batch Number is required.")

            supplier_id = to_int_id(request.form.get("supplier_id"))
            qty = parse_positive_int(request.form.get("quantity"), "Quantity Received")
            purchase_price = parse_non_negative_float(request.form.get("purchase_price"), "Purchase Price")
            mrp = parse_non_negative_float(request.form.get("mrp"), "MRP")
            selling_price = parse_non_negative_float(request.form.get("selling_price"), "Selling Price")
            mfg_date = parse_date_value(request.form.get("mfg_date"), "Manufacturing Date", required=False)
            expiry_date = parse_date_value(request.form.get("expiry_date"), "Expiry Date", required=True)
            purchase_date = parse_date_value(
                request.form.get("purchase_date") or format_date(today_date()),
                "Purchase Date",
                required=True,
            )
            invoice_no = clean_str(request.form.get("invoice_no"), 50)
            notes = clean_str(request.form.get("notes"), 255)

            if mfg_date and expiry_date <= mfg_date:
                raise ValueError("Expiry Date must be after Manufacturing Date.")

            record_stock_inward(
                product_id=product_id,
                batch_number=batch_number,
                supplier_id=supplier_id,
                quantity=qty,
                purchase_price=purchase_price,
                mrp=mrp,
                selling_price=selling_price,
                mfg_date=mfg_date,
                expiry_date=expiry_date,
                purchase_date=purchase_date,
                invoice_no=invoice_no,
                notes=notes,
            )
            trigger_auto_alerts(current_app._get_current_object())
            flash(f"Added {qty} units to batch '{batch_number}' successfully.", "success")
            return redirect(url_for("stock.inward"))
        except ValueError as err:
            flash(str(err), "danger")

    products_map = {p.id: p.product_name for p in Product.query.all()}
    suppliers_map = {s.id: s.supplier_name for s in suppliers}
    recent = StockInward.query.order_by(StockInward.created_at.desc()).limit(20).all()
    for item in recent:
        item.product_name = products_map.get(item.product_id, "-")
        item.supplier_name = suppliers_map.get(item.supplier_id, "-")

    return render_template(
        "stock/inward.html",
        products=products,
        suppliers=suppliers,
        recent_inwards=recent,
        today_str=format_date(today_date()),
    )


@stock_bp.route("/outward", methods=["GET", "POST"])
@login_required
def outward():
    products = Product.query.filter_by(status="Active").order_by(Product.product_name.asc()).all()

    if request.method == "POST":
        try:
            product_id = to_int_id(request.form.get("product_id"))
            batch_id = to_int_id(request.form.get("batch_id"))
            outward_type = clean_str(request.form.get("outward_type"), 30)
            qty = parse_positive_int(request.form.get("quantity"), "Quantity")
            outward_date = parse_date_value(
                request.form.get("outward_date") or format_date(today_date()),
                "Transaction Date",
                required=True,
            )
            unit_price_raw = clean_str(request.form.get("unit_price"), 20)
            unit_price = (
                parse_non_negative_float(unit_price_raw, "Selling Price")
                if unit_price_raw
                else None
            )
            reason = clean_str(request.form.get("reason"), 255)

            if not product_id or not batch_id:
                raise ValueError("Please select both a product and a batch.")

            record_stock_outward(
                product_id=product_id,
                batch_id=batch_id,
                outward_type=outward_type,
                quantity=qty,
                outward_date=outward_date,
                unit_price=unit_price,
                reason=reason,
            )
            trigger_auto_alerts(current_app._get_current_object())
            flash(f"Stock outward ({outward_type}) recorded for {qty} units.", "success")
            return redirect(url_for("stock.outward"))
        except ValueError as err:
            flash(str(err), "danger")

    products_map = {p.id: p.product_name for p in Product.query.all()}
    recent = StockOutward.query.order_by(StockOutward.created_at.desc()).limit(20).all()
    for item in recent:
        item.product_name = products_map.get(item.product_id, "-")

    return render_template(
        "stock/outward.html",
        products=products,
        recent_outwards=recent,
        today_str=format_date(today_date()),
    )


@stock_bp.route("/adjustment", methods=["GET", "POST"])
@login_required
def adjustment():
    products = Product.query.filter_by(status="Active").order_by(Product.product_name.asc()).all()

    if request.method == "POST":
        try:
            product_id = to_int_id(request.form.get("product_id"))
            batch_id = to_int_id(request.form.get("batch_id"))
            adj_type = clean_str(request.form.get("outward_type"), 30) or "Adjustment"
            if adj_type not in {"Damaged", "Expired", "Adjustment"}:
                adj_type = "Adjustment"
            qty = parse_positive_int(request.form.get("quantity"), "Adjustment Quantity")
            adj_date = parse_date_value(
                request.form.get("outward_date") or format_date(today_date()),
                "Adjustment Date",
                required=True,
            )
            reason = clean_str(request.form.get("reason"), 255)
            if not reason:
                raise ValueError("Please enter a reason for stock adjustment/loss.")
            if not product_id or not batch_id:
                raise ValueError("Please select both a product and a batch.")

            record_stock_outward(
                product_id=product_id,
                batch_id=batch_id,
                outward_type=adj_type,
                quantity=qty,
                outward_date=adj_date,
                reason=reason,
            )
            trigger_auto_alerts(current_app._get_current_object())
            flash(f"Stock adjustment ({adj_type}) recorded successfully.", "success")
            return redirect(url_for("stock.adjustment"))
        except ValueError as err:
            flash(str(err), "danger")

    products_map = {p.id: p.product_name for p in Product.query.all()}
    adjustments = (
        StockOutward.query.filter(
            StockOutward.outward_type.in_(["Damaged", "Expired", "Adjustment"])
        )
        .order_by(StockOutward.created_at.desc())
        .limit(20)
        .all()
    )
    for item in adjustments:
        item.product_name = products_map.get(item.product_id, "-")

    return render_template(
        "stock/adjustment.html",
        products=products,
        adjustments=adjustments,
        today_str=format_date(today_date()),
    )


@stock_bp.route("/history")
@login_required
def history():
    mtype = clean_str(request.args.get("type"), 20)
    product_id = clean_str(request.args.get("product_id"), 20)

    query = StockMovement.query
    if mtype:
        query = query.filter(StockMovement.movement_type == mtype)
    pid_int = to_int_id(product_id)
    if pid_int:
        query = query.filter(StockMovement.product_id == pid_int)

    products = Product.query.order_by(Product.product_name.asc()).all()
    products_map = {p.id: p.product_name for p in products}
    movements = query.order_by(StockMovement.created_at.desc()).limit(100).all()
    for m in movements:
        m.product_name = products_map.get(m.product_id, "-")

    return render_template(
        "stock/history.html",
        movements=movements,
        products=products,
        selected_type=mtype,
        selected_product=product_id,
    )


@stock_bp.route("/suppliers", methods=["GET", "POST"])
@login_required
def suppliers():
    if request.method == "POST":
        try:
            name = clean_str(request.form.get("supplier_name"), 200)
            if not name:
                raise ValueError("Supplier Name is required.")
            sup = Supplier(
                supplier_name=name,
                contact_person=clean_str(request.form.get("contact_person"), 100),
                phone=clean_str(request.form.get("phone"), 25),
                email=clean_str(request.form.get("email"), 120),
                address=clean_str(request.form.get("address"), 255),
            )
            db.session.add(sup)
            db.session.commit()
            flash(f"Supplier '{name}' added.", "success")
            return redirect(url_for("stock.suppliers"))
        except ValueError as err:
            flash(str(err), "danger")

    supplier_list = Supplier.query.order_by(Supplier.supplier_name.asc()).all()
    return render_template("stock/suppliers.html", suppliers=supplier_list)


@stock_bp.route("/api/product-batches/<int:product_id>")
@login_required
def api_product_batches(product_id):
    """Return batches for a product (with sellable flag) for outward/sales dropdowns."""
    only_sellable = request.args.get("sellable") == "1"
    batches = (
        Batch.query.filter(Batch.product_id == product_id, Batch.available_qty > 0)
        .order_by(Batch.expiry_date.asc())
        .all()
    )
    payload = []
    for b in batches:
        sellable, reason = is_batch_sellable(b)
        if only_sellable and not sellable:
            continue
        payload.append(
            {
                "id": b.id,
                "batch_number": b.batch_number,
                "available_qty": int(b.available_qty),
                "selling_price": float(b.selling_price),
                "mrp": float(b.mrp),
                "expiry_date": format_date(b.expiry_date),
                "status": b.status,
                "sellable": sellable,
                "blocked_reason": reason,
            }
        )
    return jsonify(payload)
