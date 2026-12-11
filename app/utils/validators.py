"""Input sanitization, validation, and safe file upload utilities."""

import os
import re
import uuid
from datetime import date, datetime
from werkzeug.utils import secure_filename


def clean_str(value, max_len: int = 255) -> str:
    """Strip whitespace, remove control characters, and bound length."""
    if value is None:
        return ""
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(value)).strip()
    return text[:max_len]


def parse_positive_int(value, field_name: str, allow_zero: bool = False) -> int:
    """Parse an integer and ensure it is positive (or >= 0 if allow_zero)."""
    try:
        parsed = int(str(value).strip())
    except (ValueError, TypeError):
        raise ValueError(f"{field_name} must be a valid whole number.")
    if allow_zero:
        if parsed < 0:
            raise ValueError(f"{field_name} cannot be negative.")
    else:
        if parsed <= 0:
            raise ValueError(f"{field_name} must be greater than zero.")
    return parsed


def parse_non_negative_float(value, field_name: str, allow_zero: bool = True) -> float:
    """Parse a decimal number rounded to 2 decimal places."""
    try:
        parsed = round(float(str(value).strip()), 2)
    except (ValueError, TypeError):
        raise ValueError(f"{field_name} must be a valid number.")
    if allow_zero and parsed < 0:
        raise ValueError(f"{field_name} cannot be negative.")
    if not allow_zero and parsed <= 0:
        raise ValueError(f"{field_name} must be greater than zero.")
    return parsed


def parse_date_value(value, field_name: str = "Date", required: bool = True):
    """Parse YYYY-MM-DD (or DD/MM/YYYY) into a Python datetime.date for MySQL DATE columns."""
    if value is None or str(value).strip() == "":
        if required:
            raise ValueError(f"{field_name} is required.")
        return None

    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value

    raw = str(value).strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%m/%Y", "%Y-%m"):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"{field_name} must be in YYYY-MM-DD format.")


def allowed_image_file(filename: str, allowed_extensions=None) -> bool:
    """Check if uploaded filename has an allowed image extension."""
    if not filename or "." not in filename:
        return False
    allowed = allowed_extensions or {"png", "jpg", "jpeg", "webp"}
    ext = filename.rsplit(".", 1)[1].lower()
    return ext in allowed


def save_uploaded_image(file_storage, destination_folder: str, allowed_extensions=None) -> str:
    """Validate and save an uploaded image with a safe unique filename."""
    if not file_storage or not file_storage.filename:
        return ""

    if not allowed_image_file(file_storage.filename, allowed_extensions):
        raise ValueError("Invalid image type. Allowed formats: PNG, JPG, JPEG, WEBP.")

    from PIL import Image

    file_storage.stream.seek(0)
    try:
        with Image.open(file_storage.stream) as img:
            img.verify()
    except Exception:
        raise ValueError("Uploaded file is not a valid image.")
    finally:
        file_storage.stream.seek(0)

    os.makedirs(destination_folder, exist_ok=True)
    ext = secure_filename(file_storage.filename).rsplit(".", 1)[1].lower()
    unique_name = f"{uuid.uuid4().hex}.{ext}"
    save_path = os.path.join(destination_folder, unique_name)
    file_storage.save(save_path)
    return unique_name
