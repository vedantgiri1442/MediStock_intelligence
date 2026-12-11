"""Authentication routes (Admin / Pharmacy Owner Login & Logout)."""

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.database.mysql import check_db_connection
from app.models.models import User
from app.utils.validators import clean_str

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))

    db_ok, db_err = check_db_connection()

    if request.method == "POST":
        if not db_ok:
            flash(
                "MySQL database is not reachable. Please start MySQL Server and run scripts/setup_db.py.",
                "danger",
            )
            return render_template("auth/login.html", db_ok=db_ok, db_err=db_err)

        username = clean_str(request.form.get("username"), 80)
        password = request.form.get("password", "")

        user = User.find_by_username(username)
        if user and user.check_password(password):
            login_user(user, remember=bool(request.form.get("remember")))
            flash(f"Welcome back, {user.full_name}!", "success")
            next_page = request.args.get("next")
            if next_page and next_page.startswith("/"):
                return redirect(next_page)
            return redirect(url_for("main.dashboard"))

        flash("Invalid username or password.", "danger")

    return render_template("auth/login.html", db_ok=db_ok, db_err=db_err)


@auth_bp.route("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been logged out securely.", "info")
    return redirect(url_for("auth.login"))
