"""Main dashboard routes pulling live statistics and Chart.js datasets from MySQL."""

from collections import Counter
from datetime import timedelta
from flask import Blueprint, render_template
from flask_login import login_required
from sqlalchemy import func, or_

from app.database.mysql import db
from app.models.models import Batch, Notification, Product, Sale, StockInward, StockOutward
from app.services.inventory_service import (
    calculate_reorder_list,
    classify_batch_expiry,
    get_settings,
    get_usable_stock_map,
)
from app.utils.helpers import today_date

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
@main_bp.route("/dashboard")
@login_required
def dashboard():
    today = today_date()
    settings = get_settings()
    near_days = int(settings.near_expiry_days or 30)
    expiry_cutoff = today + timedelta(days=near_days)

    products = Product.query.filter_by(status="Active").all()
    products_map = {p.id: p.product_name for p in Product.query.all()}
    usable_map = get_usable_stock_map(today)

    total_products = len(products)
    total_available_stock = sum(usable_map.values())

    low_stock_list = calculate_reorder_list(settings)
    low_stock_count = len(low_stock_list)

    near_expiry_count = Batch.query.filter(
        Batch.status == "Active",
        Batch.available_qty > 0,
        Batch.expiry_date >= today,
        Batch.expiry_date <= expiry_cutoff,
    ).count()

    expired_count = Batch.query.filter(
        Batch.available_qty > 0,
        or_(Batch.expiry_date < today, Batch.status == "Expired"),
    ).count()

    today_sales_amount = float(
        db.session.query(func.coalesce(func.sum(Sale.total_amount), 0.0))
        .filter(Sale.sale_date == today)
        .scalar()
        or 0.0
    )

    recent_inwards = []
    for item in StockInward.query.order_by(StockInward.created_at.desc()).limit(5).all():
        recent_inwards.append(
            {
                "product_name": products_map.get(item.product_id, "-"),
                "batch_number": item.batch_number,
                "quantity": item.quantity,
            }
        )

    recent_outwards = []
    for item in StockOutward.query.order_by(StockOutward.created_at.desc()).limit(5).all():
        recent_outwards.append(
            {
                "product_name": products_map.get(item.product_id, "-"),
                "batch_number": item.batch_number,
                "outward_type": item.outward_type,
                "quantity": item.quantity,
            }
        )

    recent_notifications = (
        Notification.query.order_by(Notification.created_at.desc()).limit(5).all()
    )

    # Chart 1: Product Category Chart
    cat_counts = Counter((p.category or "Other") for p in products)
    category_labels = list(cat_counts.keys()) or ["No Products"]
    category_values = list(cat_counts.values()) or [0]

    # Chart 2: Stock Availability Chart
    in_stock_cnt = 0
    low_cnt = 0
    out_cnt = 0
    default_min = int(settings.default_min_stock or 10)
    for p in products:
        qty = usable_map.get(p.id, 0)
        min_lvl = int(p.min_stock_level if p.min_stock_level is not None else default_min)
        if qty == 0:
            out_cnt += 1
        elif qty <= min_lvl:
            low_cnt += 1
        else:
            in_stock_cnt += 1

    # Chart 3: Sales Overview Chart (Last 7 days)
    sales_labels = []
    sales_values = []
    for i in range(6, -1, -1):
        day = today - timedelta(days=i)
        day_total = float(
            db.session.query(func.coalesce(func.sum(Sale.total_amount), 0.0))
            .filter(Sale.sale_date == day)
            .scalar()
            or 0.0
        )
        sales_labels.append(day.strftime("%d %b"))
        sales_values.append(round(day_total, 2))

    # Chart 4: Expiry Status Chart
    expiry_buckets = {"Safe": 0, "<=30 Days": 0, "<=60 Days": 0, "<=90 Days": 0, "Expired": 0}
    for b in Batch.query.filter(Batch.available_qty > 0).all():
        bucket = classify_batch_expiry(b, near_days, today)["bucket"]
        if bucket == "expired":
            expiry_buckets["Expired"] += 1
        elif bucket == "30":
            expiry_buckets["<=30 Days"] += 1
        elif bucket == "60":
            expiry_buckets["<=60 Days"] += 1
        elif bucket == "90":
            expiry_buckets["<=90 Days"] += 1
        else:
            expiry_buckets["Safe"] += 1

    return render_template(
        "dashboard/index.html",
        total_products=total_products,
        total_available_stock=total_available_stock,
        low_stock_count=low_stock_count,
        near_expiry_count=near_expiry_count,
        expired_count=expired_count,
        today_sales_amount=today_sales_amount,
        recent_inwards=recent_inwards,
        recent_outwards=recent_outwards,
        recent_notifications=recent_notifications,
        category_labels=category_labels,
        category_values=category_values,
        stock_avail_values=[in_stock_cnt, low_cnt, out_cnt],
        sales_labels=sales_labels,
        sales_values=sales_values,
        expiry_labels=list(expiry_buckets.keys()),
        expiry_values=list(expiry_buckets.values()),
    )
