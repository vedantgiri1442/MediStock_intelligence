"""Flask application factory for MediStock Intelligence (MySQL backend)."""

import os
from flask import Flask, send_from_directory
from flask_login import LoginManager

from config import Config
from app.database.mysql import init_db
from app.models.models import Notification, Settings, User

login_manager = LoginManager()


@login_manager.user_loader
def load_user(user_id):
    return User.find_by_id(user_id)


def create_app(config_class=Config):
    """Create and configure the Flask application instance."""
    app = Flask(__name__)
    app.config.from_object(config_class)

    for key in (
        "UPLOAD_FOLDER",
        "PRODUCT_UPLOAD_FOLDER",
        "OCR_UPLOAD_FOLDER",
        "BARCODE_IMAGES_FOLDER",
        "REPORTS_FOLDER",
    ):
        os.makedirs(app.config[key], exist_ok=True)

    init_db(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message_category = "warning"

    @app.context_processor
    def inject_globals():
        try:
            unread_count = Notification.query.filter_by(is_read=False).count()
            recent_alerts = (
                Notification.query.filter_by(is_read=False)
                .order_by(Notification.created_at.desc())
                .limit(5)
                .all()
            )
            settings_row = Settings.query.filter_by(key="pharmacy_settings").first()
            return {
                "unread_notif_count": unread_count,
                "recent_alerts": recent_alerts,
                "pharmacy_name": settings_row.pharmacy_name if settings_row else "MediStock Intelligence",
            }
        except Exception:
            return {
                "unread_notif_count": 0,
                "recent_alerts": [],
                "pharmacy_name": "MediStock Intelligence",
            }

    @app.route("/uploads/products/<path:filename>")
    def uploaded_product_image(filename):
        return send_from_directory(app.config["PRODUCT_UPLOAD_FOLDER"], filename)

    from app.routes.auth import auth_bp
    from app.routes.main import main_bp
    from app.routes.products import products_bp
    from app.routes.batches import batches_bp
    from app.routes.stock import stock_bp
    from app.routes.monitoring import monitoring_bp
    from app.routes.sales import sales_bp
    from app.routes.reports import reports_bp
    from app.routes.notifications import notifications_bp
    from app.routes.settings import settings_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(products_bp)
    app.register_blueprint(batches_bp)
    app.register_blueprint(stock_bp)
    app.register_blueprint(monitoring_bp)
    app.register_blueprint(sales_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(settings_bp)

    return app
