"""Tests for Barcode lookup API and OCR text parsing (no invented data)."""

import io
from PIL import Image
from app.database.mysql import db
from app.models.models import Product
from app.services.ocr_service import extract_medicine_details, parse_medicine_text


def test_ocr_parser_extracts_only_present_fields():
    sample_text = """
    DOLO-650 TABLETS
    Composition: Each tablet contains Paracetamol IP 650mg
    Mfg. by: Micro Labs Limited
    Batch No: DL26B09
    Mfg Date: 03/2026
    Exp Date: 02/2028
    MRP Rs. 33.75
    """
    parsed = parse_medicine_text(sample_text)
    assert parsed["product_name"] == "DOLO-650 TABLETS"
    assert "Micro Labs" in parsed["manufacturer"]
    assert "Paracetamol" in parsed["composition"]
    assert parsed["batch_number"] == "DL26B09"
    assert parsed["mfg_date"] == "2026-03-01"
    assert parsed["expiry_date"] == "2028-02-01"
    assert parsed["mrp"] == "33.75"


def test_ocr_parser_never_invents_missing_fields():
    partial_text = "BATCH NO: XYZ99"
    parsed = parse_medicine_text(partial_text)
    assert parsed["batch_number"] == "XYZ99"
    assert parsed["mrp"] == ""
    assert parsed["expiry_date"] == ""
    assert parsed["manufacturer"] == ""


def test_ocr_missing_tesseract_returns_graceful_error():
    res = extract_medicine_details("nonexistent.png", tesseract_cmd=r"C:\no\such\tesseract.exe")
    assert res["success"] is False
    assert "Tesseract OCR engine was not found" in res["error"]


def test_barcode_lookup_api(auth_client):
    from datetime import timedelta
    from app.services.inventory_service import record_stock_inward
    from app.utils.helpers import today_date

    prod = Product(
        product_code="PRD-BC1",
        product_name="Calpol 500",
        category="Tablets",
        manufacturer="GSK",
        barcode="8909876543210",
        pack_size="15 Tabs",
        unit="Strips",
        min_stock_level=10,
        status="Active",
    )
    db.session.add(prod)
    db.session.commit()

    today = today_date()
    record_stock_inward(prod.id, "CP-101", None, 20, 12.0, 20.0, 18.5, today, today + timedelta(days=90), today)

    hit = auth_client.get("/products/api/barcode-lookup?barcode=8909876543210").get_json()
    assert hit["found"] is True
    assert hit["product_name"] == "Calpol 500"
    assert hit["latest_batch"]["purchase_price"] == 12.0
    assert hit["latest_batch"]["mrp"] == 20.0
    assert hit["fefo_batch"]["batch_number"] == "CP-101"
    assert hit["fefo_batch"]["selling_price"] == 18.5

    miss = auth_client.get("/products/api/barcode-lookup?barcode=0000000000000").get_json()
    assert miss["found"] is False


def test_api_barcode_image_handles_blank_and_invalid_uploads(auth_client):
    # Valid PNG with no barcode returns decoded=False gracefully
    buf = io.BytesIO()
    Image.new("RGB", (120, 80), color="white").save(buf, format="PNG")
    buf.seek(0)
    resp = auth_client.post(
        "/products/api/barcode-image",
        data={"barcode_image": (buf, "blank.png")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["decoded"] is False

    # Disallowed extension rejected cleanly
    bad_resp = auth_client.post(
        "/products/api/barcode-image",
        data={"barcode_image": (io.BytesIO(b"not an image"), "malware.txt")},
        content_type="multipart/form-data",
    )
    assert bad_resp.status_code == 400
    assert bad_resp.get_json()["decoded"] is False


def test_api_barcode_image_decodes_real_barcode_and_quick_register(auth_client):
    import numpy as np
    import zxingcpp
    from PIL import ImageOps

    barcode_val = "8901234567890"
    bc = zxingcpp.create_barcode(barcode_val, zxingcpp.BarcodeFormat.EAN13)
    raw_img = bc.to_image(scale=4)
    pil_img = ImageOps.expand(Image.fromarray(np.asarray(raw_img)), border=20, fill="white")
    buf = io.BytesIO()
    pil_img.save(buf, format="PNG")
    buf.seek(0)

    resp = auth_client.post(
        "/products/api/barcode-image",
        data={"barcode_image": (buf, "ean13.png")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["decoded"] is True
    assert payload["barcode"] == barcode_val
    assert payload["found"] is False

    # Quick-register product directly from scanner page
    save_resp = auth_client.post(
        "/products/api/quick-register",
        data={
            "barcode": barcode_val,
            "product_name": "Scanned Crocin 650",
            "category": "Pain Relief",
            "manufacturer": "GSK",
            "pack_size": "15 Tablets",
            "unit": "Strips",
            "min_stock_level": "10",
        },
    )
    assert save_resp.status_code == 200
    save_data = save_resp.get_json()
    assert save_data["saved"] is True
    assert save_data["found"] is True
    assert save_data["product_name"] == "Scanned Crocin 650"


def test_mobile_camera_bridge_push_poll_and_qr(app, client, auth_client):
    import numpy as np
    import zxingcpp
    from PIL import ImageOps

    # 1. QR PNG endpoint generates valid PNG
    qr_resp = auth_client.get("/products/api/mobile-qr.png")
    assert qr_resp.status_code == 200
    assert qr_resp.data[:8] == b"\x89PNG\r\n\x1a\n"

    # 2. Phone with valid bridge token can open mobile scanner & push barcode image without login
    token = app.config["MOBILE_BRIDGE_TOKEN"]
    page_resp = client.get(f"/products/mobile-scanner?token={token}")
    assert page_resp.status_code == 200

    barcode_val = "8901234567890"
    bc = zxingcpp.create_barcode(barcode_val, zxingcpp.BarcodeFormat.EAN13)
    pil_img = ImageOps.expand(Image.fromarray(np.asarray(bc.to_image(scale=4))), border=20, fill="white")
    buf = io.BytesIO()
    pil_img.save(buf, format="PNG")
    buf.seek(0)

    push_resp = client.post(
        "/products/api/mobile-scan-push",
        data={"token": token, "barcode_image": (buf, "phone.png")},
        content_type="multipart/form-data",
    )
    assert push_resp.status_code == 200
    assert push_resp.get_json()["decoded"] is True
    assert push_resp.get_json()["barcode"] == barcode_val

    # 3. PC browser polls and receives the scanned barcode
    poll_resp = auth_client.get("/products/api/mobile-scan-poll?since=0")
    assert poll_resp.status_code == 200
    poll_data = poll_resp.get_json()
    assert poll_data["has_new"] is True
    assert poll_data["barcode"] == barcode_val


def test_generate_and_serve_product_barcode_image(auth_client):
    from app.services.barcode_service import decode_barcode_from_bytes

    prod = Product(
        product_code="PRD-GEN1",
        product_name="Dolo Test 650",
        category="Tablets",
        barcode="8901148100011",
        pack_size="15 Tabs",
        unit="Strips",
        min_stock_level=10,
        status="Active",
    )
    db.session.add(prod)
    db.session.commit()

    resp = auth_client.get(f"/products/{prod.id}/barcode-image")
    assert resp.status_code == 200
    assert resp.data[:8] == b"\x89PNG\r\n\x1a\n"
    decoded, _ = decode_barcode_from_bytes(resp.data)
    assert decoded == "8901148100011"
