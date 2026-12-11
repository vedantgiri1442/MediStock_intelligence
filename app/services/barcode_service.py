"""Barcode image decoding (zxing-cpp + OpenCV multi-pass), generation, and local MySQL lookup."""

import os
import re
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps
import zxingcpp

from app.models.models import Product


def _try_decode(img) -> str:
    """Run zxing-cpp, OpenCV BarcodeDetector, and QRCodeDetector on a single image matrix."""
    # 1. zxing-cpp: fast & accurate across EAN-13, EAN-8, UPC, Code128, Code39, ITF, DataMatrix, QR
    try:
        results = zxingcpp.read_barcodes(img)
        for res in results:
            if res.text and str(res.text).strip():
                return str(res.text).strip()
    except Exception:
        pass

    # 2. OpenCV BarcodeDetector
    try:
        if hasattr(cv2, "barcode") and hasattr(cv2.barcode, "BarcodeDetector"):
            detector = cv2.barcode.BarcodeDetector()
            ok, decoded_info, _, _ = detector.detectAndDecodeMulti(img)
            if ok and decoded_info:
                for val in decoded_info:
                    if val and str(val).strip():
                        return str(val).strip()
    except Exception:
        pass

    # 3. OpenCV QRCodeDetector
    try:
        qr = cv2.QRCodeDetector()
        val, _, _ = qr.detectAndDecode(img)
        if val and str(val).strip():
            return str(val).strip()
    except Exception:
        pass

    return ""


def decode_barcode_from_matrix(img) -> tuple[str, str]:
    """Decode a 1D/2D barcode from an OpenCV image array using multi-pass preprocessing."""
    if img is None:
        return "", "Could not read the image data."

    # Try original image first (fastest for live camera frames)
    code = _try_decode(img)
    if code:
        return code, ""

    # Upscale smaller images for clearer bar edges
    h, w = img.shape[:2]
    if max(h, w) < 1200:
        upscaled = cv2.resize(img, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
    else:
        upscaled = img

    gray = cv2.cvtColor(upscaled, cv2.COLOR_BGR2GRAY) if len(upscaled.shape) == 3 else upscaled
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
    _, otsu = cv2.threshold(clahe, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    for variant in (
        upscaled,
        clahe,
        otsu,
        cv2.rotate(upscaled, cv2.ROTATE_90_CLOCKWISE),
        cv2.rotate(upscaled, cv2.ROTATE_90_COUNTERCLOCKWISE),
    ):
        code = _try_decode(variant)
        if code:
            return code, ""

    return "", (
        "No barcode could be decoded from this image. "
        "Please hold the barcode steady in good lighting or enter the barcode manually."
    )


def decode_barcode_from_bytes(image_bytes: bytes) -> tuple[str, str]:
    """Decode a barcode directly from raw image bytes (used by live camera frame polling)."""
    if not image_bytes:
        return "", "Empty image payload."
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    return decode_barcode_from_matrix(img)


def decode_barcode_from_image(image_path: str) -> tuple[str, str]:
    """Decode a barcode or QR code from an image file on disk."""
    img = cv2.imread(image_path)
    return decode_barcode_from_matrix(img)


def find_product_by_barcode(barcode: str):
    """Look up a product in the local MySQL database by exact barcode."""
    if not barcode or not str(barcode).strip():
        return None
    return Product.query.filter_by(barcode=str(barcode).strip()).first()


def _create_barcode_bitmap(code_text: str):
    """Create a crisp barcode bitmap trying EAN13/EAN8 if valid, else Code128."""
    clean = str(code_text).strip()
    formats_to_try = []
    if clean.isdigit() and len(clean) == 13:
        formats_to_try.append(zxingcpp.BarcodeFormat.EAN13)
    elif clean.isdigit() and len(clean) == 8:
        formats_to_try.append(zxingcpp.BarcodeFormat.EAN8)
    formats_to_try.append(zxingcpp.BarcodeFormat.Code128)

    last_err = None
    for fmt in formats_to_try:
        try:
            bc = zxingcpp.create_barcode(clean, fmt)
            raw = bc.to_image(scale=4)
            return Image.fromarray(np.asarray(raw)).convert("RGB")
        except Exception as exc:
            last_err = exc
    raise ValueError(f"Unable to generate barcode for '{clean}': {last_err}")


def generate_product_barcode_image(product: Product, output_dir: str) -> str:
    """Generate and save a labeled scannable PNG barcode card for a product.

    Returns the saved file path, or '' if the product has no barcode/code.
    """
    code_value = (product.barcode or "").strip() or (product.product_code or "").strip()
    if not code_value:
        return ""

    os.makedirs(output_dir, exist_ok=True)
    barcode_img = _create_barcode_bitmap(code_value)
    # Add clean white quiet zone around bars so cameras & scanners read instantly
    padded = ImageOps.expand(barcode_img, border=28, fill="white")

    label_height = 68
    card_w = max(padded.width, 360)
    card_h = padded.height + label_height
    card = Image.new("RGB", (card_w, card_h), "white")

    # Center barcode horizontally
    x_offset = (card_w - padded.width) // 2
    card.paste(padded, (x_offset, 0))

    draw = ImageDraw.Draw(card)
    font = ImageFont.load_default()
    name_line = (product.product_name or "Medicine")[:42]
    code_line = f"Barcode: {code_value}   |   Code: {product.product_code}"

    draw.text((20, padded.height + 6), name_line, fill="#0f172a", font=font)
    draw.text((20, padded.height + 28), code_line, fill="#475569", font=font)

    safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", (product.product_name or "product")).strip("_")[:40]
    filename = f"{product.id}_{safe_name}_{re.sub(r'[^A-Za-z0-9_-]+', '', code_value)}.png"
    out_path = os.path.join(output_dir, filename)
    card.save(out_path, format="PNG")
    return out_path
