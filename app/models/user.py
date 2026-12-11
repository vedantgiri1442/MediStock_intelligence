"""Flask-Login user model backed by the MongoDB `users` collection."""

from datetime import datetime, timezone
from bson import ObjectId
from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.database.mongo import get_db


class User(UserMixin):
    """Represents the authenticated Admin / Pharmacy Owner."""

    def __init__(self, doc: dict):
        self.doc = doc
        self.id = str(doc["_id"])
        self.username = doc.get("username", "")
        self.email = doc.get("email", "")
        self.full_name = doc.get("full_name", "Pharmacy Admin")
        self.role = doc.get("role", "admin")
        self.password_hash = doc.get("password_hash", "")
        self.is_active_flag = doc.get("is_active", True)

    @property
    def is_active(self):
        return bool(self.is_active_flag)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    @staticmethod
    def hash_password(password: str) -> str:
        return generate_password_hash(password)

    @staticmethod
    def find_by_id(user_id: str):
        try:
            oid = ObjectId(user_id)
        except Exception:
            return None
        doc = get_db().users.find_one({"_id": oid})
        return User(doc) if doc else None

    @staticmethod
    def find_by_username(username: str):
        if not username:
            return None
        doc = get_db().users.find_one({"username": username.strip()})
        return User(doc) if doc else None

    @staticmethod
    def create_admin(username: str, email: str, password: str, full_name: str = "Pharmacy Admin"):
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        doc = {
            "username": username.strip(),
            "email": email.strip().lower(),
            "full_name": full_name.strip() or "Pharmacy Admin",
            "role": "admin",
            "password_hash": User.hash_password(password),
            "is_active": True,
            "created_at": now,
            "updated_at": now,
        }
        result = get_db().users.insert_one(doc)
        doc["_id"] = result.inserted_id
        return User(doc)
