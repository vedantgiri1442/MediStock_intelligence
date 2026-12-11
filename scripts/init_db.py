from app import create_app
from app.extensions import db
from app.models.models import Settings

app = create_app()
with app.app_context():
    db.create_all()
    if not Settings.query.first():
        db.session.add(
            Settings(
                pharmacy_name="MediStock Intelligence Pharmacy",
                default_min_stock=10,
                near_expiry_days=30,
                enable_cmd=True,
            )
        )
        db.session.commit()
    print("Database tables and default settings initialized.")