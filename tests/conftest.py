"""Shared setup for every test: a fresh app with an in-memory database
and fake people built with the seed_fake_data.py helpers (NFR-05)."""
from datetime import date, time

import pytest

from app import create_app
from config import TestConfig
from models import db as _db
from seed_fake_data import add_doctor, add_patient, add_user


@pytest.fixture
def app():
    app = create_app(TestConfig)
    with app.app_context():
        yield app
        _db.session.remove()
        _db.drop_all()
        _db.engine.dispose()  # close the in-memory database


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def db(app):
    return _db


@pytest.fixture
def dr_lee(db):
    return add_doctor(db, name="Lee Jun-ho", specialty="Family medicine",
                      start_time=time(9, 0), end_time=time(17, 0))


@pytest.fixture
def dr_han(db):
    return add_doctor(db, name="Han Mi-rae", specialty="Pediatrics",
                      start_time=time(10, 0), end_time=time(18, 0))


@pytest.fixture
def kim(db):
    return add_patient(db, name="Kim Min-jun", birth_date=date(1990, 3, 14),
                       phone="010-1234-5678")


@pytest.fixture
def park(db):
    return add_patient(db, name="Park Seo-yeon",
                       birth_date=date(1985, 7, 2), phone="010-2222-3333")


@pytest.fixture
def sign_in(client, db):
    """sign_in("Receptionist") makes a user of that role who already chose
    a password, logs in with the test client and returns the client."""
    def _sign_in(role, username=None):
        username = username or f"test.{role.lower()}"
        add_user(db, username, f"Test {role}", role,
                 password="Fake-pass-99", must_change_password=False)
        db.session.commit()
        client.post("/login", data={"username": username,
                                    "password": "Fake-pass-99"})
        return client
    return _sign_in
