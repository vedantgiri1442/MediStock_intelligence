"""Common helper functions for ID parsing, code generation, and date formatting."""

from datetime import date, datetime, timezone
import uuid


def to_int_id(value):
    """Safely convert string or int to positive integer ID, else return None."""
    try:
        val = int(str(value).strip())
        return val if val > 0 else None
    except (ValueError, TypeError):
        return None


def utc_now() -> datetime:
    """Return current naive UTC datetime."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def today_date() -> date:
    """Return today's local date."""
    return date.today()


def generate_code(prefix: str) -> str:
    """Generate a short readable unique code like PRD-20261210-A1B2."""
    stamp = datetime.now().strftime("%Y%m%d")
    token = uuid.uuid4().hex[:4].upper()
    return f"{prefix}-{stamp}-{token}"


def format_date(dt, fmt: str = "%Y-%m-%d") -> str:
    """Format a date/datetime cleanly or return '-' when missing."""
    if not dt:
        return "-"
    if isinstance(dt, str):
        return dt
    return dt.strftime(fmt)
