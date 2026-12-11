"""Tests for Admin authentication, route protection, and Product Management."""

from app.models.models import Product


def test_unauthenticated_redirects_to_login(client):
    resp = client.get("/products/", follow_redirects=False)
    assert resp.status_code == 302
    assert "/auth/login" in resp.location


def test_invalid_login_rejected(client):
    resp = client.post(
        "/auth/login",
        data={"username": "testadmin", "password": "wrongpassword"},
        follow_redirects=True,
    )
    assert b"Invalid username or password" in resp.data


def test_add_product_and_prevent_duplicate(auth_client):
    resp = auth_client.post(
        "/products/add",
        data={
            "product_name": "Azithromycin 500mg",
            "category": "Antibiotics",
            "manufacturer": "Cipla Ltd",
            "composition": "Azithromycin IP 500mg",
            "barcode": "8901234000999",
            "pack_size": "5 Tablets",
            "unit": "Strips",
            "min_stock_level": "12",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Azithromycin 500mg" in resp.data
    assert Product.query.count() == 1

    dup_resp = auth_client.post(
        "/products/add",
        data={
            "product_name": "Different Name",
            "category": "Antibiotics",
            "barcode": "8901234000999",
            "pack_size": "10 Tablets",
            "unit": "Strips",
            "min_stock_level": "5",
        },
        follow_redirects=True,
    )
    assert b"already exists" in dup_resp.data
    assert Product.query.count() == 1


def test_product_search_and_filter(auth_client):
    auth_client.post(
        "/products/add",
        data={
            "product_name": "Cetirizine 10mg",
            "category": "Tablets",
            "barcode": "89010001",
            "pack_size": "10 Tablets",
            "unit": "Strips",
            "min_stock_level": "10",
        },
    )
    resp = auth_client.get("/products/?q=Cetirizine")
    assert resp.status_code == 200
    assert b"Cetirizine 10mg" in resp.data
