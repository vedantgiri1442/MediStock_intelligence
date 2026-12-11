"""CMD / Python Terminal notification channel."""

from datetime import datetime


def send_cmd_alert(alert_type: str, title: str, message: str) -> tuple[str, str]:
    """Print a clearly formatted alert banner to the Python terminal."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    banner = (
        f"\n[MEDISTOCK ALERT | {timestamp}] [{alert_type}] {title}\n"
        f"  -> {message}\n"
    )
    print(banner, flush=True)
    return "Sent", ""
