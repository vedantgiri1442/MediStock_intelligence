"""Notification manager: channel dispatch, deduplication, alert scanning, and MySQL logging."""

from datetime import timedelta
import threading

from app.database.mysql import db
from app.models.models import Batch, Notification, Product
from app.notifications.cmd_notifier import send_cmd_alert
from app.notifications.email_notifier import send_email_alert
from app.notifications.sms_notifier import send_sms_alert
from app.notifications.whatsapp_notifier import send_whatsapp_alert
from app.services.inventory_service import calculate_reorder_list, get_settings
from app.utils.helpers import today_date, utc_now


ALERT_CATEGORY_MAP = {
    "Low Stock Alert": "alert_low_stock",
    "Near-Expiry Alert": "alert_near_expiry",
    "Expired Stock Alert": "alert_expired",
    "Reorder Reminder": "alert_reorder",
}


def _is_duplicate(dedup_key: str, channel: str) -> bool:
    """Prevent duplicate alerts for the same item, category, and channel within 24 hours."""
    if not dedup_key:
        return False
    cutoff = utc_now() - timedelta(hours=24)
    existing = Notification.query.filter(
        Notification.dedup_key == dedup_key,
        Notification.channel == channel,
        Notification.created_at >= cutoff,
    ).first()
    return existing is not None


def _dispatch_to_channel(
    config: dict,
    settings,
    channel: str,
    alert_type: str,
    title: str,
    message: str,
    product_id: int = None,
    batch_id: int = None,
    dedup_key: str = "",
    force: bool = False,
):
    if not force and _is_duplicate(dedup_key, channel):
        return None

    test_mode = bool(settings.test_mode if settings.test_mode is not None else config.get("NOTIFICATION_TEST_MODE", True))
    status = "Skipped"
    error_log = ""

    if channel == "CMD":
        status, error_log = send_cmd_alert(alert_type, title, message)
    elif channel == "Email":
        recipient = settings.recipient_email or settings.email or config.get("ALERT_RECIPIENT_EMAIL", "")
        status, error_log = send_email_alert(config, recipient, title, message, test_mode=test_mode)
    elif channel == "WhatsApp":
        recipient = settings.recipient_whatsapp or settings.mobile or config.get("ALERT_RECIPIENT_WHATSAPP", "")
        status, error_log = send_whatsapp_alert(config, recipient, title, message, test_mode=test_mode)
    elif channel == "SMS":
        recipient = settings.recipient_sms or settings.mobile or config.get("ALERT_RECIPIENT_SMS", "")
        status, error_log = send_sms_alert(config, recipient, title, message, test_mode=test_mode)

    notif = Notification(
        alert_type=alert_type,
        channel=channel,
        title=title,
        message=message,
        product_id=product_id,
        batch_id=batch_id,
        dedup_key=dedup_key,
        status=status,
        error_log=error_log or "",
        is_read=False,
    )
    db.session.add(notif)
    db.session.commit()
    return notif


def dispatch_alert(
    config: dict,
    alert_type: str,
    title: str,
    message: str,
    product_id: int = None,
    batch_id: int = None,
    dedup_key: str = "",
    force: bool = False,
) -> list:
    """Dispatch an alert to all enabled notification channels."""
    settings = get_settings()
    cat_attr = ALERT_CATEGORY_MAP.get(alert_type)
    if cat_attr and not force and not getattr(settings, cat_attr, True):
        return []

    channels = []
    if settings.enable_cmd:
        channels.append("CMD")
    if settings.enable_email:
        channels.append("Email")
    if settings.enable_whatsapp:
        channels.append("WhatsApp")
    if settings.enable_sms:
        channels.append("SMS")

    sent = []
    for ch in channels:
        notif = _dispatch_to_channel(
            config=config,
            settings=settings,
            channel=ch,
            alert_type=alert_type,
            title=title,
            message=message,
            product_id=product_id,
            batch_id=batch_id,
            dedup_key=dedup_key,
            force=force,
        )
        if notif:
            sent.append(notif)
    return sent


def send_test_notification(config: dict, channel: str) -> Notification:
    """Send a manual test notification through the requested channel."""
    settings = get_settings()
    return _dispatch_to_channel(
        config=config,
        settings=settings,
        channel=channel,
        alert_type="System Test",
        title=f"Test Notification ({channel})",
        message=f"This is a test alert from {settings.pharmacy_name or 'MediStock Intelligence'}.",
        dedup_key="",
        force=True,
    )


def scan_and_dispatch_alerts(config: dict) -> int:
    """Scan inventory for expired stock, near-expiry stock, low stock, and reorder reminders."""
    today = today_date()
    settings = get_settings()
    near_days = int(settings.near_expiry_days or 30)
    cutoff = today + timedelta(days=near_days)

    products_map = {p.id: p for p in Product.query.all()}
    created_count = 0

    # 1. Expired Stock Alerts
    expired_batches = Batch.query.filter(
        Batch.available_qty > 0, Batch.expiry_date < today
    ).all()
    for b in expired_batches:
        p = products_map.get(b.product_id)
        pname = p.product_name if p else "Unknown Medicine"
        msg = (
            f"{pname} (Batch {b.batch_number}) expired on "
            f"{b.expiry_date.strftime('%Y-%m-%d')} with {b.available_qty} units in stock. Remove from sale."
        )
        res = dispatch_alert(
            config,
            alert_type="Expired Stock Alert",
            title=f"Expired Stock: {pname}",
            message=msg,
            product_id=b.product_id,
            batch_id=b.id,
            dedup_key=f"expired:{b.id}:{today.strftime('%Y-%m-%d')}",
        )
        created_count += len(res)

    # 2. Near-Expiry Alerts
    near_batches = Batch.query.filter(
        Batch.status == "Active",
        Batch.available_qty > 0,
        Batch.expiry_date >= today,
        Batch.expiry_date <= cutoff,
    ).all()
    for b in near_batches:
        p = products_map.get(b.product_id)
        pname = p.product_name if p else "Unknown Medicine"
        days_left = (b.expiry_date - today).days
        msg = (
            f"{pname} (Batch {b.batch_number}) expires in {days_left} day(s) on "
            f"{b.expiry_date.strftime('%Y-%m-%d')}. Available: {b.available_qty}."
        )
        res = dispatch_alert(
            config,
            alert_type="Near-Expiry Alert",
            title=f"Near Expiry ({days_left}d): {pname}",
            message=msg,
            product_id=b.product_id,
            batch_id=b.id,
            dedup_key=f"near_expiry:{b.id}:{today.strftime('%Y-%m-%d')}",
        )
        created_count += len(res)

    # 3. Low Stock & 4. Reorder Reminders
    for item in calculate_reorder_list(settings):
        pid = item["product_id"]
        msg_low = (
            f"{item['product_name']} has only {item['usable_stock']} {item['unit']} usable stock "
            f"(Minimum: {item['min_stock_level']})."
        )
        res_low = dispatch_alert(
            config,
            alert_type="Low Stock Alert",
            title=f"Low Stock: {item['product_name']}",
            message=msg_low,
            product_id=pid,
            dedup_key=f"low_stock:{pid}:{today.strftime('%Y-%m-%d')}",
        )
        created_count += len(res_low)

        if item["reorder_qty"] > 0:
            msg_reorder = (
                f"Reorder suggested for {item['product_name']}: order {item['reorder_qty']} {item['unit']} "
                f"(Target: {item['desired_target_stock']}, Usable: {item['usable_stock']})."
            )
            res_re = dispatch_alert(
                config,
                alert_type="Reorder Reminder",
                title=f"Reorder Reminder: {item['product_name']}",
                message=msg_reorder,
                product_id=pid,
                dedup_key=f"reorder:{pid}:{today.strftime('%Y-%m-%d')}",
            )
            created_count += len(res_re)

    return created_count


def trigger_auto_alerts(app):
    """Automatically scan and dispatch Mail/SMS/CMD alerts after stock or sales changes."""
    if app.config.get("TESTING"):
        try:
            scan_and_dispatch_alerts(app.config)
        except Exception:
            pass
        return

    def _run():
        with app.app_context():
            try:
                scan_and_dispatch_alerts(app.config)
            except Exception:
                pass

    threading.Thread(target=_run, daemon=True).start()
