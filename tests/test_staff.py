"""US-02 add doctor, US-03 staff accounts (FR-03, FR-04). Increment 0
adds the tests for `flask create-admin`."""
import pytest

from models import User
from services.staff import StaffError, StaffService
from seed_fake_data import add_user


def run_create_admin(app, username, name, password, again=None):
    answers = [username, name, password, again or password]
    return app.test_cli_runner().invoke(
        args=["create-admin"], input="\n".join(answers) + "\n")


def test_create_admin_command_makes_hashed_admin(app):
    result = run_create_admin(app, "admin", "Choi Da-eun", "Fake-admin-1")
    assert result.exit_code == 0, result.output
    assert "Admin account admin created." in result.output
    admin = User.query.filter_by(username="admin").one()
    assert admin.role == "Admin"
    assert admin.name == "Choi Da-eun"
    assert admin.password_hash != "Fake-admin-1"
    assert admin.check_password("Fake-admin-1")
    assert admin.active
    assert not admin.must_change_password  # the admin chose it


def test_create_admin_hides_the_password(app):
    result = run_create_admin(app, "admin", "Choi Da-eun", "Fake-admin-1")
    assert "Fake-admin-1" not in result.output


def test_create_admin_refuses_existing_username(app, db):
    add_user(db, "admin", "Oh Ha-na", "Receptionist")
    db.session.commit()
    result = run_create_admin(app, "admin", "Choi Da-eun", "Fake-admin-1")
    assert result.exit_code != 0
    assert "already exists" in result.output
    assert User.query.filter_by(role="Admin").count() == 0


def test_create_admin_refuses_short_password(app):
    result = run_create_admin(app, "admin", "Choi Da-eun", "short7c")
    assert result.exit_code != 0
    assert "at least 8 characters" in result.output
    assert User.query.count() == 0


def test_create_admin_asks_again_when_passwords_differ(app):
    answers = "admin\nChoi Da-eun\nFake-admin-1\nOther-pass-2\n" \
              "Fake-admin-1\nFake-admin-1\n"
    result = app.test_cli_runner().invoke(args=["create-admin"],
                                          input=answers)
    assert result.exit_code == 0, result.output
    assert User.query.filter_by(username="admin").one().check_password(
        "Fake-admin-1")


@pytest.mark.parametrize("username, name", [
    ("", "Choi Da-eun"),
    ("admin", ""),
    ("admin", "x" * 51),
])
def test_create_admin_checks_username_and_name(db, username, name):
    with pytest.raises(StaffError):
        StaffService(db).create_admin(username, name, "Fake-admin-1")
