"""Tests for FEFO Sales, Expired/Quarantined Batch Blocking, Expiry Classification & Reorder Formula."""

from datetime import timedelta
import pytest

from app.database.mysql import db
from app.models.models import Batch, Product, Sale
from app.services.inventory_service import (
    calculate_reorder_list,
    classify_batch_expiry,
    record_fefo_sale,
    record_stock_inward,
)
from app.utils.helpers import today_date


def test_fefo_sale_and_expired_quarantined_blocking(app):
    today = today_date()
    prod = Product(
        product_code="PRD-FEFO",
        product_name="Amoxycillin 500",
        category="Antibiotics",
        min_stock_level=10,
        stock_on_order=0,
        status="Active",
    )
    db.session.add(prod)
    db.session.commit()
    pid = prod.id

    exp_inw = record_stock_inward(
        pid, "B-EXP", None, 20, 10.0, 20.0, 18.0, today - timedelta(days=300), today - timedelta(days=5), today
    )
    b1_inw = record_stock_inward(
        pid, "B-SOON", None, 10, 10.0, 20.0, 18.0, today - timedelta(days=60), today + timedelta(days=20), today
    )
    b2_inw = record_stock_inward(
        pid, "B-LATER", None, 25, 10.0, 20.0, 18.0, today - timedelta(days=30), today + timedelta(days=200), today
    )

    with pytest.raises(ValueError, match="(?i)expired"):
        record_fefo_sale(pid, 2, today, batch_id=exp_inw["batch_id"])

    b2 = db.session.get(Batch, b2_inw["batch_id"])
    b2.status = "Quarantined"
    db.session.commit()
    with pytest.raises(ValueError, match="Quarantined"):
        record_fefo_sale(pid, 2, today, batch_id=b2.id)
    b2.status = "Active"
    db.session.commit()

    results = record_fefo_sale(pid, 15, today)
    assert len(results) == 2
    assert db.session.get(Batch, b1_inw["batch_id"]).available_qty == 0
    assert db.session.get(Batch, b2_inw["batch_id"]).available_qty == 20
    assert db.session.get(Batch, exp_inw["batch_id"]).available_qty == 20
    assert Sale.query.count() == 2


def test_expiry_classification_and_reorder_formula(app):
    today = today_date()
    assert classify_batch_expiry({"expiry_date": today - timedelta(days=1)}, 30, today)["bucket"] == "expired"
    assert classify_batch_expiry({"expiry_date": today + timedelta(days=15)}, 30, today)["bucket"] == "30"
    assert classify_batch_expiry({"expiry_date": today + timedelta(days=45)}, 30, today)["bucket"] == "60"
    assert classify_batch_expiry({"expiry_date": today + timedelta(days=75)}, 30, today)["bucket"] == "90"
    assert classify_batch_expiry({"expiry_date": today + timedelta(days=180)}, 30, today)["bucket"] == "safe"

    prod = Product(
        product_code="PRD-REORD",
        product_name="Vitamin D3",
        category="Vitamins",
        unit="Strips",
        min_stock_level=10,
        stock_on_order=5,
        status="Active",
    )
    db.session.add(prod)
    db.session.commit()
    record_stock_inward(prod.id, "B-V1", None, 5, 40.0, 60.0, 55.0, None, today + timedelta(days=150), today)

    suggestions = calculate_reorder_list()
    assert len(suggestions) == 1
    assert suggestions[0]["reorder_qty"] == 20
