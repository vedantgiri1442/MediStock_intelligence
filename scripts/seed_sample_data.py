"""Seed realistic pharmacy sample data into MySQL for testing and college demo."""

import os
import sys
from datetime import timedelta

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app
from app.database.mysql import check_db_connection, db
from app.models.models import Product, Supplier
from app.notifications.manager import scan_and_dispatch_alerts
from app.services.inventory_service import record_fefo_sale, record_stock_inward, record_stock_outward
from app.utils.helpers import today_date


def seed_database(config):
    """Populate suppliers, products, batches (safe, near-expiry, expired), inward, outward, and sales."""
    today = today_date()

    if Product.query.count() > 0:
        print("[INFO] Database already contains products. Skipping duplicate seed.")
        return

    # 1. Suppliers
    suppliers_data = [
        Supplier(supplier_name="MedPlus Distributors Pvt Ltd", contact_person="Rajesh Sharma", phone="+919820112233", email="orders@medplusdist.in", address="Mumbai Pharma Hub"),
        Supplier(supplier_name="Apollo Health Supplies", contact_person="Sneha Kulkarni", phone="+919811445566", email="supply@apollohealth.in", address="Pune Medical Park"),
        Supplier(supplier_name="CureWell Pharma Agencies", contact_person="Amit Verma", phone="+919765432100", email="sales@curewell.in", address="Nashik Industrial Area"),
    ]
    db.session.add_all(suppliers_data)
    db.session.flush()
    sup_ids = [s.id for s in suppliers_data]

    # 2. Products
    products = [
        Product(
            product_code="PRD-SAMPLE-001",
            product_name="Dolo 650 Tablet",
            category="Pain Relief",
            manufacturer="Micro Labs Ltd",
            composition="Paracetamol IP 650mg",
            barcode="8901148100011",
            pack_size="15 Tablets",
            unit="Strips",
            min_stock_level=20,
            stock_on_order=0,
            status="Active",
        ),
        Product(
            product_code="PRD-SAMPLE-002",
            product_name="Augmentin 625 Duo",
            category="Antibiotics",
            manufacturer="GlaxoSmithKline",
            composition="Amoxycillin 500mg + Clavulanic Acid 125mg",
            barcode="8901526200022",
            pack_size="10 Tablets",
            unit="Strips",
            min_stock_level=15,
            stock_on_order=10,
            status="Active",
        ),
        Product(
            product_code="PRD-SAMPLE-003",
            product_name="Benadryl Cough Formula",
            category="Syrups & Suspensions",
            manufacturer="Johnson & Johnson",
            composition="Diphenhydramine + Ammonium Chloride",
            barcode="8901012300033",
            pack_size="150 ml",
            unit="Bottles",
            min_stock_level=12,
            stock_on_order=0,
            status="Active",
        ),
        Product(
            product_code="PRD-SAMPLE-004",
            product_name="Pan-D Capsule PR",
            category="Capsules",
            manufacturer="Alkem Laboratories",
            composition="Pantoprazole 40mg + Domperidone 30mg",
            barcode="8901450400044",
            pack_size="15 Capsules",
            unit="Strips",
            min_stock_level=25,
            stock_on_order=0,
            status="Active",
        ),
        Product(
            product_code="PRD-SAMPLE-005",
            product_name="Shelcal 500 Tablet",
            category="Vitamins & Supplements",
            manufacturer="Torrent Pharmaceuticals",
            composition="Calcium 500mg + Vitamin D3 250 IU",
            barcode="8902100500055",
            pack_size="15 Tablets",
            unit="Strips",
            min_stock_level=15,
            stock_on_order=0,
            status="Active",
        ),
        Product(
            product_code="PRD-SAMPLE-006",
            product_name="Betadine Ointment 20g",
            category="Ointments & Creams",
            manufacturer="Win-Medicare Pvt Ltd",
            composition="Povidone-Iodine 5% w/w",
            barcode="8901720600066",
            pack_size="20 g",
            unit="Tubes",
            min_stock_level=10,
            stock_on_order=0,
            status="Active",
        ),
    ]
    db.session.add_all(products)
    db.session.commit()
    pids = [p.id for p in products]

    # 3. Stock Inward + Batches (covering Safe, <=30d, <=60d, <=90d, and Expired)
    record_stock_inward(pids[0], "DL-2026-A", sup_ids[0], 40, 22.0, 34.0, 32.0, today - timedelta(days=180), today + timedelta(days=25), today - timedelta(days=10), "INV-1001")
    record_stock_inward(pids[0], "DL-2026-B", sup_ids[0], 60, 22.0, 34.0, 32.0, today - timedelta(days=60), today + timedelta(days=240), today - timedelta(days=5), "INV-1002")

    record_stock_inward(pids[1], "AG-501", sup_ids[1], 12, 145.0, 210.0, 198.0, today - timedelta(days=120), today + timedelta(days=52), today - timedelta(days=12), "INV-1003")

    record_stock_inward(pids[2], "BN-OLD", sup_ids[1], 5, 85.0, 128.0, 120.0, today - timedelta(days=400), today - timedelta(days=14), today - timedelta(days=200), "INV-0901")
    record_stock_inward(pids[2], "BN-NEW", sup_ids[1], 25, 88.0, 130.0, 125.0, today - timedelta(days=30), today + timedelta(days=300), today - timedelta(days=4), "INV-1004")

    record_stock_inward(pids[3], "PD-771", sup_ids[2], 14, 130.0, 199.0, 185.0, today - timedelta(days=90), today + timedelta(days=80), today - timedelta(days=7), "INV-1005")
    record_stock_inward(pids[4], "SH-310", sup_ids[2], 50, 95.0, 144.0, 138.0, today - timedelta(days=45), today + timedelta(days=365), today - timedelta(days=3), "INV-1006")

    inw_bet = record_stock_inward(pids[5], "BT-09", sup_ids[0], 4, 65.0, 98.0, 92.0, today - timedelta(days=60), today + timedelta(days=180), today - timedelta(days=6), "INV-1007")
    record_stock_outward(pids[5], inw_bet["batch_id"], "Damaged", 4, today - timedelta(days=2), reason="Tubes crushed in transit")

    # 4. Sample FEFO Sales across recent days
    record_fefo_sale(pids[0], 10, today - timedelta(days=3), customer_name="Amit Patel")
    record_fefo_sale(pids[4], 5, today - timedelta(days=2), customer_name="Priya Nair")
    record_fefo_sale(pids[3], 4, today - timedelta(days=1), customer_name="Suresh Joshi")
    record_fefo_sale(pids[0], 8, today, customer_name="Rohan Desai")
    record_fefo_sale(pids[2], 3, today, customer_name="Walk-in Customer")

    # 5. Generate initial alerts via notification manager
    scan_and_dispatch_alerts(config)
    print("[OK] Sample pharmacy data seeded successfully into MySQL!")


def main():
    app = create_app()
    with app.app_context():
        ok, err = check_db_connection()
        if not ok:
            print(f"[ERROR] MySQL is not reachable: {err}")
            sys.exit(1)
        seed_database(app.config)


if __name__ == "__main__":
    main()
