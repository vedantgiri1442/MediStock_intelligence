"""End-to-end smoke test seeding sample data and rendering every UI page."""

from app.models.models import Batch, Product
from scripts.seed_sample_data import seed_database


def test_all_pages_render_with_seeded_data(app, auth_client):
    seed_database(app.config)

    sample_product = Product.query.first()
    sample_batch = Batch.query.first()
    assert sample_product is not None
    assert sample_batch is not None

    routes = [
        "/dashboard",
        "/products/",
        "/products/add",
        f"/products/{sample_product.id}",
        f"/products/{sample_product.id}/edit",
        "/products/barcode",
        "/products/ocr",
        "/batches/",
        "/batches/add",
        f"/batches/{sample_batch.id}/edit",
        "/stock/inward",
        "/stock/outward",
        "/stock/adjustment",
        "/stock/history",
        "/stock/suppliers",
        f"/stock/api/product-batches/{sample_product.id}",
        "/monitoring/expiry",
        "/monitoring/expiry?window=expired",
        "/monitoring/expiry?window=30",
        "/monitoring/low-stock",
        "/monitoring/reorder",
        "/sales/record",
        "/sales/history",
        "/reports/?type=product",
        "/reports/?type=current_stock",
        "/reports/?type=low_stock",
        "/reports/?type=expiry",
        "/reports/?type=expired",
        "/reports/?type=sales",
        "/reports/?type=stock_inward",
        "/reports/?type=stock_outward",
        "/reports/?type=batch_wise",
        "/notifications/",
        "/notifications/settings",
        "/settings/pharmacy",
        "/settings/account",
    ]

    for route in routes:
        resp = auth_client.get(route)
        assert resp.status_code == 200, f"Route {route} returned {resp.status_code}"
        if not route.startswith("/stock/api/"):
            assert b"medistockIntelligency pharma" in resp.data
            assert b"Vedant Giri" in resp.data
