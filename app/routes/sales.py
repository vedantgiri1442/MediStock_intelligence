"""Sales management routes: FEFO sale recording, Sales History, and Daily Summary (MySQL)."""

from collections import defaultdict
from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import login_required

from app.models.models import Product, Sale
from app.notifications.manager import trigger_auto_alerts
from app.services.inventory_service import get_usable_stock_map, record_fefo_sale
from app.utils.helpers import format_date, today_date, to_int_id
from app.utils.validators import (
    clean_str,
    parse_date_value,
    parse_non_negative_float,
    parse_positive_int,
)

sales_bp = Blueprint("sales", __name__, url_prefix="/sales")


@sales_bp.route("/record", methods=["GET", "POST"])
@login_required
def record():
    products = Product.query.filter_by(status="Active").order_by(Product.product_name.asc()).all()
    usable_map = get_usable_stock_map()
    for p in products:
        p.usable_stock = usable_map.get(p.id, 0)

    if request.method == "POST":
        try:
            product_id = to_int_id(request.form.get("product_id"))
            if not product_id:
                raise ValueError("Please select a valid product.")

            qty = parse_positive_int(request.form.get("quantity_sold"), "Sold Quantity")
            sale_date = parse_date_value(
                request.form.get("sale_date") or format_date(today_date()),
                "Sale Date",
                required=True,
            )
            price_raw = clean_str(request.form.get("selling_price"), 20)
            selling_price = (
                parse_non_negative_float(price_raw, "Selling Price", allow_zero=False)
                if price_raw
                else None
            )
            batch_raw = clean_str(request.form.get("batch_id"), 20)
            batch_id = to_int_id(batch_raw) if batch_raw and batch_raw != "FEFO" else None
            customer_name = clean_str(request.form.get("customer_name"), 100) or "Walk-in Customer"

            results = record_fefo_sale(
                product_id=product_id,
                quantity=qty,
                sale_date=sale_date,
                selling_price=selling_price,
                batch_id=batch_id,
                customer_name=customer_name,
            )
            codes = ", ".join(r["sale_code"] for r in results if r.get("sale_code"))
            trigger_auto_alerts(current_app._get_current_object())
            flash(f"Sale recorded successfully! Reference: {codes}", "success")
            return redirect(url_for("sales.record"))
        except ValueError as err:
            flash(str(err), "danger")

    products_map = {p.id: p.product_name for p in Product.query.all()}
    recent_sales = Sale.query.order_by(Sale.created_at.desc()).limit(15).all()
    for s in recent_sales:
        s.product_name = products_map.get(s.product_id, "-")

    return render_template(
        "sales/record.html",
        products=products,
        recent_sales=recent_sales,
        today_str=format_date(today_date()),
    )


@sales_bp.route("/history")
@login_required
def history():
    product_id = clean_str(request.args.get("product_id"), 20)
    date_from = clean_str(request.args.get("date_from"), 20)
    date_to = clean_str(request.args.get("date_to"), 20)

    query = Sale.query
    pid_int = to_int_id(product_id)
    if pid_int:
        query = query.filter(Sale.product_id == pid_int)
    try:
        if date_from:
            query = query.filter(Sale.sale_date >= parse_date_value(date_from, "From Date"))
        if date_to:
            query = query.filter(Sale.sale_date <= parse_date_value(date_to, "To Date"))
    except ValueError as err:
        flash(str(err), "warning")

    products = Product.query.order_by(Product.product_name.asc()).all()
    products_map = {p.id: p.product_name for p in products}
    sales_list = query.order_by(Sale.sale_date.desc(), Sale.id.desc()).all()

    daily_summary = defaultdict(lambda: {"count": 0, "qty": 0, "revenue": 0.0})
    product_summary = defaultdict(lambda: {"product_name": "-", "qty": 0, "revenue": 0.0})
    total_revenue = 0.0
    total_units = 0

    for s in sales_list:
        pname = products_map.get(s.product_id, "-")
        s.product_name = pname
        qty = int(s.quantity_sold or 0)
        amt = float(s.total_amount or 0)
        total_revenue += amt
        total_units += qty

        day_key = format_date(s.sale_date)
        daily_summary[day_key]["count"] += 1
        daily_summary[day_key]["qty"] += qty
        daily_summary[day_key]["revenue"] += amt

        product_summary[s.product_id]["product_name"] = pname
        product_summary[s.product_id]["qty"] += qty
        product_summary[s.product_id]["revenue"] += amt

    return render_template(
        "sales/history.html",
        sales=sales_list,
        products=products,
        selected_product=product_id,
        date_from=date_from,
        date_to=date_to,
        total_revenue=round(total_revenue, 2),
        total_units=total_units,
        daily_summary=sorted(daily_summary.items(), reverse=True),
        product_summary=sorted(product_summary.values(), key=lambda x: x["revenue"], reverse=True),
    )
