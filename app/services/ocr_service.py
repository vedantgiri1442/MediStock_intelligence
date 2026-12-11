"""Medicine packaging OCR service using OpenCV and Tesseract OCR.

Extracts printed text strictly from the image and parses identifiable fields
without inventing missing values.
"""

import os
import re
import shutil
import cv2
import pytesseract


def _resolve_tesseract_cmd(configured_path: str = "") -> str:
    """Locate the Tesseract executable from config, PATH, or standard Windows dirs."""
    candidates = [
        configured_path,
        shutil.which("tesseract") or "",
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return ""


def preprocess_image_for_ocr(image_path: str):
    """Load an image with OpenCV and produce enhanced grayscale + thresholded variants."""
    img = cv2.imread(image_path)
    if img is None:
        raise ValueError("Unable to read uploaded image with OpenCV.")

    # Upscale small images for clearer character recognition
    h, w = img.shape[:2]
    if max(h, w) < 1000:
        scale = 2.0 if max(h, w) < 600 else 1.5
        img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    denoised = cv2.bilateralFilter(gray, 9, 75, 75)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(denoised)
    _, thresh = cv2.threshold(enhanced, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return enhanced, thresh


def _normalize_date_str(raw: str) -> str:
    """Convert matched date string (DD/MM/YYYY, MM/YYYY, etc.) to YYYY-MM-DD if valid."""
    raw = raw.strip().replace(".", "/").replace("-", "/")
    # DD/MM/YYYY or DD/MM/YY
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{2,4})$", raw)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if y < 100:
            y += 2000
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return f"{y:04d}-{mo:02d}-{d:02d}"
    # MM/YYYY or MM/YY
    m2 = re.match(r"^(\d{1,2})/(\d{2,4})$", raw)
    if m2:
        mo, y = int(m2.group(1)), int(m2.group(2))
        if y < 100:
            y += 2000
        if 1 <= mo <= 12:
            return f"{y:04d}-{mo:02d}-01"
    return ""


def parse_medicine_text(raw_text: str) -> dict:
    """Parse printed medicine fields from OCR text. Leaves absent fields empty."""
    extracted = {
        "product_name": "",
        "manufacturer": "",
        "composition": "",
        "batch_number": "",
        "mfg_date": "",
        "expiry_date": "",
        "mrp": "",
    }
    if not raw_text:
        return extracted

    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]

    # Batch Number
    batch_match = re.search(
        r"(?:batch\s*(?:no\.?|number)?|b\.?\s*no\.?|lot\s*(?:no\.?)?)\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-\/]{2,20})",
        raw_text,
        re.IGNORECASE,
    )
    if batch_match:
        extracted["batch_number"] = batch_match.group(1).strip().upper()

    # Manufacturing Date
    mfg_match = re.search(
        r"(?:mfg\.?\s*(?:date|dt\.?)?|mfd\.?)\s*[:\-]?\s*(\d{1,2}[\/\-\.]\d{1,2}[\/\-\.]\d{2,4}|\d{1,2}[\/\-\.]\d{2,4})",
        raw_text,
        re.IGNORECASE,
    )
    if mfg_match:
        extracted["mfg_date"] = _normalize_date_str(mfg_match.group(1))

    # Expiry Date
    exp_match = re.search(
        r"(?:exp\.?\s*(?:date|dt\.?)?|expiry|use\s*before)\s*[:\-]?\s*(\d{1,2}[\/\-\.]\d{1,2}[\/\-\.]\d{2,4}|\d{1,2}[\/\-\.]\d{2,4})",
        raw_text,
        re.IGNORECASE,
    )
    if exp_match:
        extracted["expiry_date"] = _normalize_date_str(exp_match.group(1))

    # MRP
    mrp_match = re.search(
        r"(?:m\.?r\.?p\.?|price)\s*[:\-]?\s*(?:rs\.?|inr|₹)?\s*(\d+(?:\.\d{1,2})?)",
        raw_text,
        re.IGNORECASE,
    )
    if mrp_match:
        extracted["mrp"] = mrp_match.group(1).strip()

    # Manufacturer
    for line in lines:
        m = re.search(
            r"(?:mfg\.?\s*by|manufactured\s*by|marketed\s*by)\s*[:\-]?\s*(.+)",
            line,
            re.IGNORECASE,
        )
        if m:
            extracted["manufacturer"] = m.group(1).strip()[:150]
            break

    # Composition
    comp_parts = []
    for line in lines:
        if re.search(
            r"(?:composition|each\s+(?:tablet|capsule|5\s*ml|ml)\s+contains|\b(?:mg|mcg|iu|ml)\b)",
            line,
            re.IGNORECASE,
        ):
            cleaned = re.sub(r"^composition\s*[:\-]?\s*", "", line, flags=re.IGNORECASE).strip()
            if cleaned and len(cleaned) >= 4:
                comp_parts.append(cleaned)
    if comp_parts:
        extracted["composition"] = "; ".join(comp_parts[:2])[:250]

    # Product Name (first meaningful medicine-like line not starting with metadata keywords)
    skip_pattern = re.compile(
        r"^(?:batch|b\.?\s*no|mfg|mfd|exp|mrp|m\.r\.p|composition|each|store|keep|dosage|schedule|manufactured|marketed)",
        re.IGNORECASE,
    )
    for line in lines:
        if len(line) >= 3 and not skip_pattern.match(line) and re.search(r"[A-Za-z]{3,}", line):
            extracted["product_name"] = line[:150]
            break

    return extracted


def extract_medicine_details(image_path: str, tesseract_cmd: str = "") -> dict:
    """Run OpenCV preprocessing and Tesseract OCR on a medicine package image."""
    cmd = _resolve_tesseract_cmd(tesseract_cmd)
    if not cmd:
        return {
            "success": False,
            "raw_text": "",
            "extracted": parse_medicine_text(""),
            "error": (
                "Tesseract OCR engine was not found on this system. "
                "Please install Tesseract OCR (or configure TESSERACT_CMD in .env) or use Manual Entry."
            ),
        }

    pytesseract.pytesseract.tesseract_cmd = cmd

    try:
        enhanced, thresh = preprocess_image_for_ocr(image_path)
        text_enhanced = pytesseract.image_to_string(enhanced, config="--psm 6")
        text_thresh = pytesseract.image_to_string(thresh, config="--psm 6")
        raw_text = text_enhanced if len(text_enhanced.strip()) >= len(text_thresh.strip()) else text_thresh

        if not raw_text.strip():
            return {
                "success": False,
                "raw_text": "",
                "extracted": parse_medicine_text(""),
                "error": "No readable text could be extracted from the image. Try a clearer photo or enter details manually.",
            }

        return {
            "success": True,
            "raw_text": raw_text.strip(),
            "extracted": parse_medicine_text(raw_text),
            "error": None,
        }
    except Exception as exc:
        return {
            "success": False,
            "raw_text": "",
            "extracted": parse_medicine_text(""),
            "error": f"OCR processing failed: {exc}. Please enter product details manually.",
        }
