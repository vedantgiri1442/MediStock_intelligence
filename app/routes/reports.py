"""Reports routes: interactive table preview + PDF & Excel export for all 9 reports (MySQL)."""

from flask import Blueprint, Response, flash, render_template, request
from flask_login import login_required

from app.database.mysql import db
from app.models.models import Product
from app.services.inventory_service import get_settings
from app.services.report_service import (
    REPORT_DEFINITIONS,
    build_report_data,
    export_report_excel,
    export_report_pdf,
)
from app.utils.validators import clean_str, parse_date_value

reports_bp = Blueprint("reports", __name__, url_prefix="/reports")


def _extract_filters():
    report_type = clean_str(request.args.get("type"), 40) or "product"
    if report_type not in REPORT_DEFINITIONS:
        report_type = "product"
    product_id = clean_str(request.args.get("product_id"), 20)
    category = clean_str(request.args.get("category"), 80)
    date_from_str = clean_str(request.args.get("date_from"), 20)
    date_to_str = clean_str(request.args.get("date_to"), 20)

    start_dt = None
    end_dt = None
    try:
        if date_from_str:
            start_dt = parse_date_value(date_from_str, "From Date")
        if date_to_str:
            end_dt = parse_date_value(date_to_str, "To Date")
    except ValueError as err:
        flash(str(err), "warning")

    return {
        "report_type": report_type,
        "product_id": product_id,
        "category": category,
        "date_from": date_from_str,
        "date_to": date_to_str,
        "start_dt": start_dt,
        "end_dt": end_dt,
    }


@reports_bp.route("/")
@login_required
def index():
    filters = _extract_filters()
    report_data = build_report_data(
        report_type=filters["report_type"],
        start_date=filters["start_dt"],
        end_date=filters["end_dt"],
        product_id=filters["product_id"],
        category=filters["category"],
    )

    products = Product.query.order_by(Product.product_name.asc()).all()
    categories = sorted(row[0] for row in db.session.query(Product.category).distinct().all() if row[0])

    return render_template(
        "reports/index.html",
        report_definitions=REPORT_DEFINITIONS,
        report_data=report_data,
        products=products,
        categories=categories,
        filters=filters,
    )


@reports_bp.route("/export/<fmt>")
@login_required
def export(fmt):
    filters = _extract_filters()
    report_data = build_report_data(
        report_type=filters["report_type"],
        start_date=filters["start_dt"],
        end_date=filters["end_dt"],
        product_id=filters["product_id"],
        category=filters["category"],
    )
    pharmacy_name = get_settings().pharmacy_name or "MediStock Intelligence"
    filename_base = f"medistock_{filters['report_type']}_report"

    if fmt == "excel":
        data = export_report_excel(report_data, pharmacy_name)
        return Response(
            data,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename={filename_base}.xlsx"},
        )

    if fmt == "pdf":
        data = export_report_pdf(report_data, pharmacy_name)
        return Response(
            data,
            mimetype="application/pdf",
            headers={"Content-Disposition": f"attachment; filename={filename_base}.pdf"},
        )

    flash("Unsupported export format.", "warning")
    return index()
