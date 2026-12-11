"""Pytest fixtures using isolated TestConfig (SQLite in-memory matching MySQL schema)."""

import os
import sys
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app
from app.database.mysql import db, ensure_default_settings
from app.models.models import User
from config import TestConfig


@pytest.fixture
def app():
    app = create_app(TestConfig)
    with app.app_context():
        db.drop_all()
        db.create_all()
        ensure_default_settings(app)
        User.create_admin(
            username="testadmin",
            email="testadmin@medistock.local",
            password="TestPassword123",
            full_name="Test Admin",
        )
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def auth_client(client):
    resp = client.post(
        "/auth/login",
        data={"username": "testadmin", "password": "TestPassword123"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    return client


@pytest.fixture
def db_session(app):
    return db.session
