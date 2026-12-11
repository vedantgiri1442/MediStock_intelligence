"""Monitoring routes: Expiry Monitoring, Low Stock Monitoring, and Reorder Suggestions (MySQL)."""

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import login_required

from app.database.mysql import db
from app.models.models import Batch, Product
from app.services.inventory_service import (
    calculate_reorder_list,
    classify_batch_expiry,
    get_settings,
    get_usable_stock_map,
)
from app.utils.helpers import today_date, to_int_id, utc_now
from app.utils.validators import clean_str, parse_positive_int

monitoring_bp = Blueprint("monitoring", __name__, url_prefix="/monitoring")


@monitoring_bp.route("/expiry")
@login_required
def expiry():
    settings = get_settings()
    near_days = int(settings.near_expiry_days or 30)
    window_filter = clean_str(request.args.get("window"), 20) or "all"
    today = today_date()

    products_map = {p.id: p for p in Product.query.all()}
    batches = Batch.query.filter(Batch.available_qty > 0).order_by(Batch.expiry_date.asc()).all()

    expired_items = []
    within_30 = []
    within_60 = []
    within_90 = []
    filtered_items = []

    for b in batches:
        p = products_map.get(b.product_id)
        info = classify_batch_expiry(b, near_days, today)
        row = {
            "id": b.id,
            "batch_number": b.batch_number,
            "available_qty": b.available_qty,
            "expiry_date": b.expiry_date,
            "product_name": p.product_name if p else "Unknown",
            "product_code": p.product_code if p else "",
            "category": p.category if p else "-",
            "expiry_info": info,
        }
        bucket = info["bucket"]
        if bucket == "expired":
            expired_items.append(row)
        elif bucket == "30":
            within_30.append(row)
        elif bucket == "60":
            within_60.append(row)
        elif bucket == "90":
            within_90.append(row)

        if window_filter == "expired" and bucket == "expired":
            filtered_items.append(row)
        elif window_filter == "30" and bucket == "30":
            filtered_items.append(row)
        elif window_filter == "60" and bucket in {"30", "60"}:
            filtered_items.append(row)
        elif window_filter == "90" and bucket in {"30", "60", "90"}:
            filtered_items.append(row)
        elif window_filter == "all" and bucket in {"expired", "30", "60", "90"}:
            filtered_items.append(row)

    return render_template(
        "monitoring/expiry.html",
        items=filtered_items,
        window_filter=window_filter,
        near_days=near_days,
        counts={
            "expired": len(expired_items),
            "d30": len(within_30),
            "d60": len(within_60),
            "d90": len(within_90),
        },
    )


@monitoring_bp.route("/low-stock")
@login_required
def low_stock():
    settings = get_settings()
    suggestions = calculate_reorder_list(settings)

    usable_map = get_usable_stock_map()
    all_products = Product.query.filter_by(status="Active").order_by(Product.product_name.asc()).all()
    for p in all_products:
        p.usable_stock = usable_map.get(p.id, 0)

    return render_template(
        "monitoring/low_stock.html",
        low_stock_items=suggestions,
        all_products=all_products,
    )


@monitoring_bp.route("/reorder", methods=["GET", "POST"])
@login_required
def reorder():
    settings = get_settings()

    if request.method == "POST":
        try:
            pid = to_int_id(request.form.get("product_id"))
            prod = db.session.get(Product, pid) if pid else None
            if not prod:
                raise ValueError("Invalid product.")
            on_order = parse_positive_int(
                request.form.get("stock_on_order", 0), "Stock Already on Order", allow_zero=True
            )
            desired_raw = clean_str(request.form.get("desired_stock"), 20)
            prod.stock_on_order = on_order
            if desired_raw:
                prod.desired_stock = parse_positive_int(
                    desired_raw, "Desired Target Stock", allow_zero=False
                )
            prod.updated_at = utc_now()
            db.session.commit()
            flash("Reorder parameters updated.", "success")
            return redirect(url_for("monitoring.reorder"))
        except ValueError as err:
            flash(str(err), "danger")

    suggestions = calculate_reorder_list(settings)
    return render_template(
        "monitoring/reorder.html",
        suggestions=suggestions,
        multiplier=settings.desired_stock_multiplier or 3,
    )
