"""Settings routes: Pharmacy Profile, Thresholds, and Admin Account Security (MySQL)."""

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.database.mysql import db
from app.models.models import User
from app.services.inventory_service import get_settings
from app.utils.helpers import utc_now
from app.utils.validators import clean_str, parse_positive_int

settings_bp = Blueprint("settings", __name__, url_prefix="/settings")


@settings_bp.route("/pharmacy", methods=["GET", "POST"])
@login_required
def pharmacy():
    current_settings = get_settings()

    if request.method == "POST":
        try:
            default_min = parse_positive_int(
                request.form.get("default_min_stock", 10),
                "Default Minimum Stock Level",
                allow_zero=True,
            )
            near_days = parse_positive_int(
                request.form.get("near_expiry_days", 30),
                "Near-Expiry Period (Days)",
                allow_zero=False,
            )
            multiplier = parse_positive_int(
                request.form.get("desired_stock_multiplier", 3),
                "Desired Stock Multiplier",
                allow_zero=False,
            )

            if not current_settings.id:
                db.session.add(current_settings)
            current_settings.pharmacy_name = clean_str(request.form.get("pharmacy_name"), 200) or "MediStock Pharmacy"
            current_settings.owner_name = clean_str(request.form.get("owner_name"), 150)
            current_settings.email = clean_str(request.form.get("email"), 120)
            current_settings.mobile = clean_str(request.form.get("mobile"), 30)
            if not current_settings.recipient_email and current_settings.email:
                current_settings.recipient_email = current_settings.email
            if not current_settings.recipient_sms and current_settings.mobile:
                current_settings.recipient_sms = current_settings.mobile
            current_settings.address = clean_str(request.form.get("address"), 300)
            current_settings.default_min_stock = default_min
            current_settings.near_expiry_days = near_days
            current_settings.desired_stock_multiplier = multiplier
            current_settings.updated_at = utc_now()
            db.session.commit()

            flash("Pharmacy profile & monitoring settings updated.", "success")
            return redirect(url_for("settings.pharmacy"))
        except ValueError as err:
            flash(str(err), "danger")

    return render_template("settings/pharmacy.html", settings=current_settings)


@settings_bp.route("/account", methods=["GET", "POST"])
@login_required
def account():
    if request.method == "POST":
        action = request.form.get("action", "profile")
        user = db.session.get(User, int(current_user.id))

        if action == "profile":
            full_name = clean_str(request.form.get("full_name"), 120)
            email = clean_str(request.form.get("email"), 120).lower()
            if not full_name or not email:
                flash("Full Name and Email are required.", "danger")
            else:
                user.full_name = full_name
                user.email = email
                user.updated_at = utc_now()
                db.session.commit()
                flash("Account profile updated.", "success")
                return redirect(url_for("settings.account"))

        elif action == "password":
            current_pw = request.form.get("current_password", "")
            new_pw = request.form.get("new_password", "")
            confirm_pw = request.form.get("confirm_password", "")
            if not user.check_password(current_pw):
                flash("Current password is incorrect.", "danger")
            elif len(new_pw) < 6:
                flash("New password must be at least 6 characters long.", "danger")
            elif new_pw != confirm_pw:
                flash("New password and confirmation do not match.", "danger")
            else:
                user.set_password(new_pw)
                user.updated_at = utc_now()
                db.session.commit()
                flash("Password changed successfully.", "success")
                return redirect(url_for("settings.account"))

    env_summary = {
        "db_name": current_app.config.get("DB_NAME", "medistock_db"),
        "db_host": current_app.config.get("DB_HOST", "localhost"),
        "tesseract_cmd": current_app.config.get("TESSERACT_CMD", ""),
        "mail_server": current_app.config.get("MAIL_SERVER", ""),
        "mail_configured": bool(current_app.config.get("MAIL_USERNAME")),
        "whatsapp_configured": bool(current_app.config.get("WHATSAPP_ACCESS_TOKEN")),
        "sms_configured": bool(current_app.config.get("SMS_API_KEY")),
    }
    return render_template("settings/account.html", env_summary=env_summary)
