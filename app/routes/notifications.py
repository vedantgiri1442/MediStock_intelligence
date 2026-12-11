"""Notifications & Alert Management routes (MySQL)."""

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import login_required

from app.database.mysql import db
from app.models.models import Notification
from app.notifications.manager import scan_and_dispatch_alerts, send_test_notification
from app.services.inventory_service import get_settings
from app.utils.helpers import utc_now
from app.utils.validators import clean_str

notifications_bp = Blueprint("notifications", __name__, url_prefix="/notifications")


@notifications_bp.route("/")
@login_required
def history():
    channel_filter = clean_str(request.args.get("channel"), 20)
    type_filter = clean_str(request.args.get("alert_type"), 40)

    query = Notification.query
    if channel_filter:
        query = query.filter(Notification.channel == channel_filter)
    if type_filter:
        query = query.filter(Notification.alert_type == type_filter)

    alerts = query.order_by(Notification.created_at.desc()).limit(100).all()
    return render_template(
        "notifications/history.html",
        alerts=alerts,
        selected_channel=channel_filter,
        selected_type=type_filter,
    )


@notifications_bp.route("/scan", methods=["POST"])
@login_required
def run_scan():
    count = scan_and_dispatch_alerts(current_app.config)
    if count > 0:
        flash(f"Alert scan completed: {count} new notification(s) dispatched.", "success")
    else:
        flash("Alert scan completed: no new duplicate-free alerts to send right now.", "info")
    return redirect(url_for("notifications.history"))


@notifications_bp.route("/mark-all-read", methods=["POST"])
@login_required
def mark_all_read():
    Notification.query.filter_by(is_read=False).update({"is_read": True})
    db.session.commit()
    flash("All notifications marked as read.", "success")
    return redirect(url_for("notifications.history"))


@notifications_bp.route("/<int:notif_id>/read", methods=["POST"])
@login_required
def mark_read(notif_id):
    notif = db.session.get(Notification, notif_id)
    if notif:
        notif.is_read = True
        db.session.commit()
    return redirect(url_for("notifications.history"))


@notifications_bp.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    current_settings = get_settings()

    if request.method == "POST":
        action = request.form.get("action", "save")
        if action == "test":
            channel = clean_str(request.form.get("test_channel"), 20) or "CMD"
            result = send_test_notification(current_app.config, channel)
            if result.status in {"Sent", "Simulated (Test Mode)"}:
                flash(f"Test notification ({channel}) status: {result.status}.", "success")
            else:
                flash(f"Test notification ({channel}) failed: {result.error_log or 'Unknown error'}", "warning")
            return redirect(url_for("notifications.settings"))

        if not current_settings.id:
            db.session.add(current_settings)
        current_settings.enable_cmd = bool(request.form.get("enable_cmd"))
        current_settings.enable_email = bool(request.form.get("enable_email"))
        current_settings.enable_whatsapp = bool(request.form.get("enable_whatsapp"))
        current_settings.enable_sms = bool(request.form.get("enable_sms"))
        current_settings.test_mode = bool(request.form.get("test_mode"))
        current_settings.alert_low_stock = bool(request.form.get("alert_low_stock"))
        current_settings.alert_near_expiry = bool(request.form.get("alert_near_expiry"))
        current_settings.alert_expired = bool(request.form.get("alert_expired"))
        current_settings.alert_reorder = bool(request.form.get("alert_reorder"))
        current_settings.recipient_email = clean_str(request.form.get("recipient_email"), 120)
        current_settings.recipient_whatsapp = clean_str(request.form.get("recipient_whatsapp"), 30)
        current_settings.recipient_sms = clean_str(request.form.get("recipient_sms"), 30)
        current_settings.updated_at = utc_now()
        db.session.commit()

        flash("Notification preferences saved.", "success")
        return redirect(url_for("notifications.settings"))

    env_status = {
        "email_configured": bool(
            current_app.config.get("MAIL_SERVER")
            and current_app.config.get("MAIL_USERNAME")
            and current_app.config.get("MAIL_PASSWORD")
        ),
        "whatsapp_configured": bool(
            current_app.config.get("WHATSAPP_PHONE_NUMBER_ID")
            and current_app.config.get("WHATSAPP_ACCESS_TOKEN")
        ),
        "sms_configured": bool(
            current_app.config.get("SMS_PROVIDER_URL")
            and current_app.config.get("SMS_API_KEY")
        ),
    }

    return render_template(
        "notifications/settings.html",
        settings=current_settings,
        env_status=env_status,
    )
