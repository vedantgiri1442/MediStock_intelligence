"""Report data builder + Excel (OpenPyXL) and PDF (ReportLab) exporters for all 9 reports."""

import io
from datetime import date, datetime, timedelta
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import or_

from app.models.models import Batch, Product, Sale, StockInward, StockOutward, Supplier
from app.services.inventory_service import (
    calculate_reorder_list,
    classify_batch_expiry,
    get_settings,
    get_total_stock_map,
    get_usable_stock_map,
)
from app.utils.helpers import format_date, today_date, to_int_id


REPORT_DEFINITIONS = {
    "product": "Product Report",
    "current_stock": "Current Stock Report",
    "low_stock": "Low Stock Report",
    "expiry": "Expiry Report (Near-Expiry)",
    "expired": "Expired Product Report",
    "sales": "Sales Report",
    "stock_inward": "Stock Inward Report",
    "stock_outward": "Stock Outward Report",
    "batch_wise": "Batch-Wise Stock Report",
}


def build_report_data(
    report_type: str,
    start_date: date = None,
    end_date: date = None,
    product_id: str = "",
    category: str = "",
) -> dict:
    """Build structured headers + rows for any of the 9 supported reports."""
    if report_type not in REPORT_DEFINITIONS:
        report_type = "product"

    title = REPORT_DEFINITIONS[report_type]
    today = today_date()
    settings = get_settings()
    near_days = int(settings.near_expiry_days or 30)

    prod_query = Product.query
    if category:
        prod_query = prod_query.filter(Product.category == category)
    pid_int = to_int_id(product_id)
    if pid_int:
        prod_query = prod_query.filter(Product.id == pid_int)

    products = prod_query.order_by(Product.product_name.asc()).all()
    products_map = {p.id: p for p in products}
    product_ids = list(products_map.keys())
    suppliers_map = {s.id: s.supplier_name for s in Supplier.query.all()}

    headers = []
    rows = []

    if report_type == "product":
        headers = [
            "Product Code", "Product Name", "Category", "Manufacturer",
            "Barcode", "Pack Size", "Unit", "Min Stock", "Status",
        ]
        for p in products:
            rows.append([
                p.product_code, p.product_name, p.category, p.manufacturer or "-",
                p.barcode or "-", p.pack_size or "-", p.unit or "-",
                p.min_stock_level, p.status,
            ])

    elif report_type == "current_stock":
        headers = [
            "Product Code", "Product Name", "Category", "Usable Stock",
            "Total Stock (Incl. Expired/Quar.)", "Min Stock Level", "Stock Status",
        ]
        usable_map = get_usable_stock_map(today)
        total_map = get_total_stock_map()
        for p in products:
            usable = usable_map.get(p.id, 0)
            total = total_map.get(p.id, 0)
            min_lvl = int(p.min_stock_level or 10)
            st = "Out of Stock" if usable == 0 else ("Low Stock" if usable <= min_lvl else "In Stock")
            rows.append([p.product_code, p.product_name, p.category, usable, total, min_lvl, st])

    elif report_type == "low_stock":
        headers = [
            "Product Code", "Product Name", "Category", "Usable Stock",
            "Min Stock Level", "Desired Stock", "Suggested Reorder Qty", "Action",
        ]
        for item in calculate_reorder_list(settings):
            if item["product_id"] not in products_map:
                continue
            rows.append([
                item["product_code"], item["product_name"], item["category"],
                item["usable_stock"], item["min_stock_level"],
                item["desired_target_stock"], item["reorder_qty"], item["suggested_action"],
            ])

    elif report_type == "expiry":
        headers = [
            "Product Name", "Category", "Batch Number", "Available Qty",
            "Expiry Date", "Days Left", "Expiry Window",
        ]
        if product_ids:
            cutoff = today + timedelta(days=max(near_days, 90))
            batches = (
                Batch.query.filter(
                    Batch.product_id.in_(product_ids),
                    Batch.available_qty > 0,
                    Batch.expiry_date >= today,
                    Batch.expiry_date <= cutoff,
                )
                .order_by(Batch.expiry_date.asc())
                .all()
            )
            for b in batches:
                p = products_map.get(b.product_id)
                info = classify_batch_expiry(b, near_days, today)
                rows.append([
                    p.product_name if p else "-", p.category if p else "-",
                    b.batch_number, b.available_qty, format_date(b.expiry_date),
                    info["days_left"], info["status"],
                ])

    elif report_type == "expired":
        headers = [
            "Product Name", "Category", "Batch Number", "Available Qty",
            "Expiry Date", "Days Past Expiry", "Batch Status",
        ]
        if product_ids:
            batches = (
                Batch.query.filter(
                    Batch.product_id.in_(product_ids),
                    Batch.available_qty > 0,
                    or_(Batch.expiry_date < today, Batch.status == "Expired"),
                )
                .order_by(Batch.expiry_date.asc())
                .all()
            )
            for b in batches:
                p = products_map.get(b.product_id)
                info = classify_batch_expiry(b, near_days, today)
                days_past = abs(info["days_left"]) if info["days_left"] is not None else "-"
                rows.append([
                    p.product_name if p else "-", p.category if p else "-",
                    b.batch_number, b.available_qty, format_date(b.expiry_date),
                    days_past, b.status,
                ])

    elif report_type == "sales":
        headers = [
            "Sale Code", "Sale Date", "Product Name", "Category",
            "Batch Number", "Qty Sold", "Unit Price", "Total Amount",
        ]
        if product_ids:
            q = Sale.query.filter(Sale.product_id.in_(product_ids))
            if start_date:
                q = q.filter(Sale.sale_date >= start_date)
            if end_date:
                q = q.filter(Sale.sale_date <= end_date)
            for s in q.order_by(Sale.sale_date.desc(), Sale.id.desc()).all():
                p = products_map.get(s.product_id)
                rows.append([
                    s.sale_code, format_date(s.sale_date),
                    p.product_name if p else "-", p.category if p else "-",
                    s.batch_number, s.quantity_sold,
                    f"{float(s.selling_price):.2f}", f"{float(s.total_amount):.2f}",
                ])

    elif report_type == "stock_inward":
        headers = [
            "Invoice No", "Purchase Date", "Product Name", "Batch Number",
            "Supplier", "Qty Received", "Purchase Price", "Total Cost",
        ]
        if product_ids:
            q = StockInward.query.filter(StockInward.product_id.in_(product_ids))
            if start_date:
                q = q.filter(StockInward.purchase_date >= start_date)
            if end_date:
                q = q.filter(StockInward.purchase_date <= end_date)
            for item in q.order_by(StockInward.purchase_date.desc(), StockInward.id.desc()).all():
                p = products_map.get(item.product_id)
                rows.append([
                    item.invoice_no, format_date(item.purchase_date),
                    p.product_name if p else "-", item.batch_number,
                    suppliers_map.get(item.supplier_id, "-"), item.quantity,
                    f"{float(item.purchase_price):.2f}", f"{float(item.total_cost):.2f}",
                ])

    elif report_type == "stock_outward":
        headers = [
            "Outward Date", "Product Name", "Batch Number", "Outward Type",
            "Quantity", "Unit Price", "Reason",
        ]
        if product_ids:
            q = StockOutward.query.filter(StockOutward.product_id.in_(product_ids))
            if start_date:
                q = q.filter(StockOutward.outward_date >= start_date)
            if end_date:
                q = q.filter(StockOutward.outward_date <= end_date)
            for item in q.order_by(StockOutward.outward_date.desc(), StockOutward.id.desc()).all():
                p = products_map.get(item.product_id)
                rows.append([
                    format_date(item.outward_date), p.product_name if p else "-",
                    item.batch_number, item.outward_type, item.quantity,
                    f"{float(item.unit_price or 0):.2f}", item.reason or "-",
                ])

    elif report_type == "batch_wise":
        headers = [
            "Product Name", "Category", "Batch Number", "Supplier",
            "Purchase Qty", "Available Qty", "MRP", "Selling Price", "Expiry Date", "Status",
        ]
        if product_ids:
            batches = (
                Batch.query.filter(Batch.product_id.in_(product_ids))
                .order_by(Batch.expiry_date.asc())
                .all()
            )
            for b in batches:
                p = products_map.get(b.product_id)
                rows.append([
                    p.product_name if p else "-", p.category if p else "-",
                    b.batch_number, suppliers_map.get(b.supplier_id, "-"),
                    b.purchase_qty, b.available_qty,
                    f"{float(b.mrp):.2f}", f"{float(b.selling_price):.2f}",
                    format_date(b.expiry_date), b.status,
                ])

    return {"report_type": report_type, "title": title, "headers": headers, "rows": rows}


def export_report_excel(report_data: dict, pharmacy_name: str = "MediStock Intelligence") -> bytes:
    """Generate an Excel (.xlsx) workbook in memory using OpenPyXL."""
    wb = Workbook()
    ws = wb.active
    ws.title = report_data["title"][:31]

    ws.append([f"{pharmacy_name} - {report_data['title']}"])
    ws.append([f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M')}"])
    ws.append([])

    ws["A1"].font = Font(size=14, bold=True, color="0F4C81")

    headers = report_data["headers"]
    ws.append(headers)

    header_fill = PatternFill(start_color="0F4C81", end_color="0F4C81", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    header_row_idx = ws.max_row
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=header_row_idx, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    for row in report_data["rows"]:
        ws.append(row)

    for col in ws.columns:
        col_letter = col[0].column_letter
        max_len = max((len(str(c.value or "")) for c in col), default=10)
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 12), 40)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_report_pdf(report_data: dict, pharmacy_name: str = "MediStock Intelligence") -> bytes:
    """Generate a clean landscape A4 PDF report in memory using ReportLab."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=landscape(A4), leftMargin=24, rightMargin=24, topMargin=24, bottomMargin=24
    )
    styles = getSampleStyleSheet()
    elements = [
        Paragraph(f"<b>{pharmacy_name}</b> — {report_data['title']}", styles["Title"]),
        Paragraph(
            f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M')} | Total Records: {len(report_data['rows'])}",
            styles["Normal"],
        ),
        Spacer(1, 12),
    ]

    headers = report_data["headers"]
    table_data = [headers]
    if report_data["rows"]:
        for r in report_data["rows"]:
            table_data.append([Paragraph(str(val), styles["BodyText"]) for val in r])
    else:
        table_data.append(["No records found for selected filters."] + [""] * (len(headers) - 1))

    table = Table(table_data, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F4C81")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 9),
                ("ALIGN", (0, 0), (-1, -1), "LEFT"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(table)
    doc.build(elements)
    return buf.getvalue()
