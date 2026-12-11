"""Batch management routes: View All Batches, Add New Batch, Edit Batch (MySQL)."""

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import login_required
from sqlalchemy import or_

from app.database.mysql import db
from app.models.models import Batch, Product, Supplier
from app.notifications.manager import trigger_auto_alerts
from app.services.inventory_service import classify_batch_expiry, get_settings, record_stock_inward
from app.utils.helpers import today_date, to_int_id, utc_now
from app.utils.validators import (
    clean_str,
    parse_date_value,
    parse_non_negative_float,
    parse_positive_int,
)

batches_bp = Blueprint("batches", __name__, url_prefix="/batches")


@batches_bp.route("/")
@login_required
def list_batches():
    status_filter = clean_str(request.args.get("status"), 30)
    search = clean_str(request.args.get("q"), 80)

    settings = get_settings()
    near_days = int(settings.near_expiry_days or 30)
    today = today_date()

    products_map = {p.id: p for p in Product.query.all()}
    suppliers_map = {s.id: s.supplier_name for s in Supplier.query.all()}

    query = Batch.query
    if status_filter:
        query = query.filter(Batch.status == status_filter)
    if search:
        matching_pids = [
            pid
            for pid, p in products_map.items()
            if search.lower() in p.product_name.lower()
            or search.lower() in p.product_code.lower()
        ]
        conds = [Batch.batch_number.ilike(f"%{search}%")]
        if matching_pids:
            conds.append(Batch.product_id.in_(matching_pids))
        query = query.filter(or_(*conds))

    batches = query.order_by(Batch.expiry_date.asc()).all()
    for b in batches:
        p = products_map.get(b.product_id)
        b.product_name = p.product_name if p else "Unknown"
        b.product_code = p.product_code if p else ""
        b.supplier_name = suppliers_map.get(b.supplier_id, "-")
        b.expiry_info = classify_batch_expiry(b, near_days, today)

    return render_template(
        "batches/list.html",
        batches=batches,
        search=search,
        selected_status=status_filter,
    )


@batches_bp.route("/add", methods=["GET", "POST"])
@login_required
def add_batch():
    products = Product.query.filter_by(status="Active").order_by(Product.product_name.asc()).all()
    suppliers = Supplier.query.order_by(Supplier.supplier_name.asc()).all()
    preselected_product = clean_str(request.args.get("product_id"), 20)

    if request.method == "POST":
        try:
            product_id = to_int_id(request.form.get("product_id"))
            if not product_id or not db.session.get(Product, product_id):
                raise ValueError("Please select a valid product.")

            batch_number = clean_str(request.form.get("batch_number"), 50).upper()
            if not batch_number:
                raise ValueError("Batch Number is required.")

            if Batch.query.filter_by(product_id=product_id, batch_number=batch_number).first():
                raise ValueError(
                    f"Batch '{batch_number}' already exists for this product. Use Stock Inward to add quantity to an existing batch."
                )

            supplier_id = to_int_id(request.form.get("supplier_id"))
            qty = parse_positive_int(request.form.get("purchase_qty"), "Purchase Quantity")
            purchase_price = parse_non_negative_float(request.form.get("purchase_price"), "Purchase Price")
            mrp = parse_non_negative_float(request.form.get("mrp"), "MRP")
            selling_price = parse_non_negative_float(request.form.get("selling_price"), "Selling Price")
            mfg_date = parse_date_value(request.form.get("mfg_date"), "Manufacturing Date", required=False)
            expiry_date = parse_date_value(request.form.get("expiry_date"), "Expiry Date", required=True)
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
                purchase_date=today_date(),
                notes="New batch registered",
            )
            trigger_auto_alerts(current_app._get_current_object())
            flash(f"Batch '{batch_number}' added successfully!", "success")
            return redirect(url_for("batches.list_batches"))
        except ValueError as err:
            flash(str(err), "danger")

    return render_template(
        "batches/add.html",
        products=products,
        suppliers=suppliers,
        preselected_product=preselected_product,
    )


@batches_bp.route("/<int:batch_id>/edit", methods=["GET", "POST"])
@login_required
def edit_batch(batch_id):
    batch = db.session.get(Batch, batch_id)
    if not batch:
        flash("Batch not found.", "warning")
        return redirect(url_for("batches.list_batches"))

    product = db.session.get(Product, batch.product_id)
    suppliers = Supplier.query.order_by(Supplier.supplier_name.asc()).all()

    if request.method == "POST":
        try:
            batch_number = clean_str(request.form.get("batch_number"), 50).upper()
            if not batch_number:
                raise ValueError("Batch Number is required.")

            dup = Batch.query.filter(
                Batch.id != batch_id,
                Batch.product_id == batch.product_id,
                Batch.batch_number == batch_number,
            ).first()
            if dup:
                raise ValueError(f"Another batch '{batch_number}' already exists for this product.")

            supplier_id = to_int_id(request.form.get("supplier_id"))
            purchase_price = parse_non_negative_float(request.form.get("purchase_price"), "Purchase Price")
            mrp = parse_non_negative_float(request.form.get("mrp"), "MRP")
            selling_price = parse_non_negative_float(request.form.get("selling_price"), "Selling Price")
            mfg_date = parse_date_value(request.form.get("mfg_date"), "Manufacturing Date", required=False)
            expiry_date = parse_date_value(request.form.get("expiry_date"), "Expiry Date", required=True)
            status = clean_str(request.form.get("status"), 30)
            if status not in {"Active", "Quarantined", "Expired"}:
                status = "Active"

            if expiry_date < today_date() and status == "Active":
                status = "Expired"

            batch.batch_number = batch_number
            batch.supplier_id = supplier_id
            batch.purchase_price = purchase_price
            batch.mrp = mrp
            batch.selling_price = selling_price
            batch.mfg_date = mfg_date
            batch.expiry_date = expiry_date
            batch.status = status
            batch.updated_at = utc_now()
            db.session.commit()
            trigger_auto_alerts(current_app._get_current_object())

            flash(f"Batch '{batch_number}' updated successfully.", "success")
            return redirect(url_for("batches.list_batches"))
        except ValueError as err:
            flash(str(err), "danger")

    return render_template(
        "batches/edit.html",
        batch=batch,
        product=product,
        suppliers=suppliers,
    )
