"""US-01 login and roles (FR-01, FR-02, FR-21). Increment 0 adds the
smoke tests for the app itself and the User model tests."""
import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from app import create_app
from config import TestConfig
from models import User
from seed_fake_data import add_user


def test_app_starts_with_test_config(app):
    assert app.testing
    assert "csrf" in app.extensions  # Flask-WTF is switched on
    assert len(app.blueprints) == 8


def test_all_seven_tables_are_created(db):
    tables = set(inspect(db.engine).get_table_names())
    assert tables == {"users", "doctors", "patients", "appointments",
                      "consultations", "prescriptions", "bills"}


def test_app_refuses_to_start_without_secret_key():
    class NoKey(TestConfig):
        SECRET_KEY = ""

    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app(NoKey)


def test_password_is_stored_only_as_hash(db):
    user = add_user(db, "seo.reception", "Seo Ji-woo", "Receptionist",
                    password="Fake-pass-99")
    assert user.password_hash != "Fake-pass-99"
    assert user.check_password("Fake-pass-99")
    assert not user.check_password("wrong-pass")


def test_set_password_hashes_and_clears_first_login_flag(db):
    user = add_user(db, "seo.reception", "Seo Ji-woo", "Receptionist")
    assert user.must_change_password
    user.set_password("New-pass-123")
    assert user.check_password("New-pass-123")
    assert user.password_hash != "New-pass-123"
    assert not user.must_change_password


def test_deactivate(db):
    user = add_user(db, "seo.reception", "Seo Ji-woo", "Receptionist")
    assert user.active
    user.deactivate()
    assert not user.active


def test_username_is_unique(db):
    add_user(db, "same.name", "Seo Ji-woo", "Receptionist")
    with pytest.raises(IntegrityError):
        add_user(db, "same.name", "Oh Ha-na", "Receptionist")
    db.session.rollback()
    assert User.query.count() == 0
