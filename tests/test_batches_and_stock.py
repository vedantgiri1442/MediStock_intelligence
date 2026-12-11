"""Tests for Batch Management, Stock Inward, Stock Outward, and Stock Movements."""

from datetime import timedelta
import pytest

from app.database.mysql import db
from app.models.models import Batch, Product, Sale, StockMovement
from app.services.inventory_service import record_stock_inward, record_stock_outward
from app.utils.helpers import today_date


def _create_product(name="Paracetamol 500mg", barcode="111222333"):
    p = Product(
        product_code="PRD-T1",
        product_name=name,
        category="Tablets",
        barcode=barcode,
        pack_size="10 Tabs",
        unit="Strips",
        min_stock_level=10,
        stock_on_order=0,
        status="Active",
    )
    db.session.add(p)
    db.session.commit()
    return p.id


def test_stock_inward_and_outward_non_negative(app):
    pid = _create_product()
    today = today_date()

    inw = record_stock_inward(
        product_id=pid,
        batch_number="B-101",
        supplier_id=None,
        quantity=30,
        purchase_price=15.0,
        mrp=25.0,
        selling_price=22.0,
        mfg_date=today - timedelta(days=30),
        expiry_date=today + timedelta(days=180),
        purchase_date=today,
    )
    batch = db.session.get(Batch, inw["batch_id"])
    assert batch.available_qty == 30
    assert StockMovement.query.filter_by(movement_type="INWARD").count() == 1

    # Damaged outward reduces stock without creating a sale
    record_stock_outward(
        product_id=pid,
        batch_id=inw["batch_id"],
        outward_type="Damaged",
        quantity=5,
        outward_date=today,
        reason="Water damage",
    )
    db.session.refresh(batch)
    assert batch.available_qty == 25
    assert Sale.query.count() == 0
    assert StockMovement.query.filter_by(movement_type="DAMAGED").count() == 1

    # Reject outward exceeding available quantity (never negative)
    with pytest.raises(ValueError, match="Insufficient stock"):
        record_stock_outward(
            product_id=pid,
            batch_id=inw["batch_id"],
            outward_type="Adjustment",
            quantity=50,
            outward_date=today,
            reason="Invalid over-deduction",
        )

    db.session.refresh(batch)
    assert batch.available_qty == 25
