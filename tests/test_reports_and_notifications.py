"""Tests for all 9 Reports (PDF & Excel) and 4-Channel Notifications + Deduplication."""

from datetime import timedelta

from app.database.mysql import db
from app.models.models import Product, Settings
from app.notifications.manager import scan_and_dispatch_alerts, send_test_notification
from app.services.inventory_service import record_stock_inward
from app.services.report_service import REPORT_DEFINITIONS, build_report_data
from app.utils.helpers import today_date


def test_all_nine_reports_and_exports(auth_client):
    today = today_date()
    prod = Product(
        product_code="PRD-RPT",
        product_name="Metformin 500mg",
        category="Tablets",
        unit="Strips",
        min_stock_level=20,
        stock_on_order=0,
        status="Active",
    )
    db.session.add(prod)
    db.session.commit()
    record_stock_inward(prod.id, "B-RPT1", None, 8, 20.0, 30.0, 28.0, None, today + timedelta(days=20), today)

    for rtype in REPORT_DEFINITIONS:
        data = build_report_data(rtype)
        assert data["report_type"] == rtype
        assert len(data["headers"]) > 0

    pdf_resp = auth_client.get("/reports/export/pdf?type=current_stock")
    assert pdf_resp.status_code == 200
    assert pdf_resp.data[:4] == b"%PDF"

    xlsx_resp = auth_client.get("/reports/export/excel?type=low_stock")
    assert xlsx_resp.status_code == 200
    assert xlsx_resp.data[:2] == b"PK"


def test_notifications_channels_and_deduplication(app):
    today = today_date()
    prod = Product(
        product_code="PRD-NOTIF",
        product_name="Insulin Pen",
        category="Injections",
        unit="Pieces",
        min_stock_level=10,
        stock_on_order=0,
        status="Active",
    )
    db.session.add(prod)
    db.session.commit()
    record_stock_inward(prod.id, "B-EXP1", None, 3, 200.0, 300.0, 280.0, None, today - timedelta(days=2), today)

    settings = Settings.query.filter_by(key="pharmacy_settings").first()
    settings.enable_cmd = True
    settings.enable_email = True
    settings.enable_whatsapp = True
    settings.enable_sms = True
    settings.test_mode = True
    settings.recipient_email = "owner@test.local"
    settings.recipient_whatsapp = "+919999999999"
    settings.recipient_sms = "+919999999999"
    db.session.commit()

    first_count = scan_and_dispatch_alerts(app.config)
    assert first_count > 0

    second_count = scan_and_dispatch_alerts(app.config)
    assert second_count == 0

    for ch in ("CMD", "Email", "WhatsApp", "SMS"):
        doc = send_test_notification(app.config, ch)
        assert doc.status in {"Sent", "Simulated (Test Mode)"}


def test_default_mail_and_sms_active_and_auto_triggered_on_sale(auth_client, app):
    today = today_date()
    settings = Settings.query.filter_by(key="pharmacy_settings").first()
    assert settings.enable_cmd is True
    assert settings.enable_email is True
    assert settings.enable_sms is True

    settings.recipient_email = "owner@test.local"
    settings.recipient_sms = "9356997709"
    db.session.commit()

    prod = Product(
        product_code="PRD-AUTO",
        product_name="Paracetamol Auto Alert",
        category="Tablets",
        unit="Strips",
        min_stock_level=10,
        stock_on_order=0,
        status="Active",
    )
    db.session.add(prod)
    db.session.commit()
    record_stock_inward(prod.id, "B-AUTO1", None, 12, 10.0, 20.0, 18.0, None, today + timedelta(days=120), today)

    # Recording a sale that drops stock below min_stock_level=10 should auto-trigger Email & SMS alerts
    from app.models.models import Notification
    resp = auth_client.post(
        "/sales/record",
        data={
            "product_id": str(prod.id),
            "batch_id": "FEFO",
            "quantity_sold": "5",
            "sale_date": today.strftime("%Y-%m-%d"),
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert Notification.query.filter_by(channel="Email", alert_type="Low Stock Alert").count() >= 1
    assert Notification.query.filter_by(channel="SMS", alert_type="Low Stock Alert").count() >= 1
