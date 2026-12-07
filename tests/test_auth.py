"""US-01 login and roles (FR-01, FR-02, FR-21, NFR-03, NFR-04).

Increment 0 added the smoke tests for the app and the User model tests.
US-01 adds one test per acceptance criterion (Section 3.1), the security
tests of Section 7.2 and the role tests for every page that exists now.
"""
import ast
import re
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app import create_app
from config import TestConfig
from models import User
from models import db as _db
from seed_fake_data import FAKE_TEMP_PASSWORD, add_user
from services import clock
from services.access import LOGIN_ERROR, require_role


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


# --- US-01 helpers -------------------------------------------------------

# Each role's own first page. Every other one must answer 403.
HOME_PAGES = {
    "Admin": "/dashboard/",
    "Receptionist": "/patients/",
    "Doctor": "/consultations/today",
    "Patient": "/portal/",
}
ROLES = tuple(HOME_PAGES)
OWN_PASSWORD = "Fake-pass-99"  # a password the user already chose
NEW_PASSWORD = "New-pass-123"


def make_user(db, role, must_change_password=False, password=OWN_PASSWORD):
    user = add_user(db, f"test.{role.lower()}", f"Test {role}", role,
                    password=password,
                    must_change_password=must_change_password)
    db.session.commit()
    return user


def log_in(client, username, password=OWN_PASSWORD):
    return client.post("/login", data={"username": username,
                                       "password": password})


def goes_to(response, path):
    return response.status_code == 302 and \
        response.headers["Location"].endswith(path)


@pytest.fixture
def fake_now(monkeypatch):
    """A clock the test can move: set fake_now.now, or add to it."""
    class FakeClock:
        now = datetime(2026, 12, 7, 10, 0)

    fake = FakeClock()
    monkeypatch.setattr(clock, "now_kst", lambda: fake.now)
    return fake


@pytest.fixture
def kim_ready(db, kim):
    """Kim has already chosen her own password (first login done)."""
    kim.user.set_password(OWN_PASSWORD)
    db.session.commit()
    return kim


# --- US-01 acceptance criteria (Section 3.1) -----------------------------

def test_receptionist_login_opens_only_receptionist_pages(client, db):
    make_user(db, "Receptionist")
    response = log_in(client, "test.receptionist")
    assert goes_to(response, "/patients/")
    assert client.get("/patients/").status_code == 200
    for role in ("Admin", "Doctor", "Patient"):
        assert client.get(HOME_PAGES[role]).status_code == 403


@pytest.mark.parametrize("path", [*HOME_PAGES.values(), "/",
                                  "/change-password"])
def test_without_login_every_page_shows_login_page(client, db, path):
    response = client.get(path)
    assert goes_to(response, "/login")
    page = client.get("/login")
    assert page.status_code == 200
    assert b"Check your records" in page.data


def test_receptionist_opening_admin_dashboard_gets_403(client, db):
    make_user(db, "Receptionist")
    log_in(client, "test.receptionist")
    response = client.get("/dashboard/")
    assert response.status_code == 403
    assert b"Access denied" in response.data


def test_kim_logs_in_at_kiosk_and_only_portal_opens(client, kim_ready):
    response = log_in(client, "P00001")
    assert goes_to(response, "/portal/")
    portal = client.get("/portal/")
    assert portal.status_code == 200
    assert b"Kim Min-jun" in portal.data
    for role in ("Admin", "Receptionist", "Doctor"):
        assert client.get(HOME_PAGES[role]).status_code == 403


def test_kiosk_session_idle_2_minutes_shows_login_page(client, kim_ready,
                                                       fake_now):
    log_in(client, "P00001")
    fake_now.now += timedelta(minutes=1, seconds=59)
    assert client.get("/portal/").status_code == 200  # still signed in
    fake_now.now += timedelta(minutes=2)
    response = client.get("/portal/")
    assert goes_to(response, "/login")
    assert b"signed out because the screen was not used" in \
        client.get("/login").data
    assert goes_to(client.get("/portal/"), "/login")  # session is gone


def test_staff_session_idle_15_minutes_shows_login_page(client, db,
                                                        fake_now):
    make_user(db, "Receptionist")
    log_in(client, "test.receptionist")
    fake_now.now += timedelta(minutes=14, seconds=59)
    assert client.get("/patients/").status_code == 200
    fake_now.now += timedelta(minutes=15)
    assert goes_to(client.get("/patients/"), "/login")


def test_staff_session_is_not_ended_after_2_minutes(client, db, fake_now):
    make_user(db, "Doctor")
    log_in(client, "test.doctor")
    fake_now.now += timedelta(minutes=5)
    assert client.get("/consultations/today").status_code == 200


@pytest.mark.parametrize("role", ROLES)
def test_unknown_page_shows_the_designed_404(client, db, role):
    """A wrong address shows a plain card with one "Back to home" button,
    like the 403 page, inside the app's design (UI review finding 15)."""
    make_user(db, role)
    log_in(client, f"test.{role.lower()}")
    response = client.get("/no-such-page")
    page = response.get_data(as_text=True)
    assert response.status_code == 404
    assert "Page not found" in page
    assert "medicore.css" in page
    assert f'href="{HOME_PAGES[role]}"' in page
    assert page.count("Back to home") == 1


def test_unknown_page_before_login_goes_to_login(client, db):
    """Signed out, the login check comes first: a wrong address leads to
    the login page, so the 404 page never shows who is not logged in."""
    assert goes_to(client.get("/no-such-page"), "/login")


def test_signed_out_message_is_info_not_success(client, db):
    """Signing out is information, not a success: it uses the tint info
    style (DESIGN.md §5; UI review finding 14)."""
    make_user(db, "Receptionist")
    log_in(client, "test.receptionist")
    client.post("/logout")
    page = client.get("/login").get_data(as_text=True)
    assert 'class="mc-flash mc-flash-info"' in page
    assert "mc-flash-success" not in page


@pytest.mark.parametrize("role", ROLES)
def test_logout_ends_session_and_shows_login_page(client, db, role):
    make_user(db, role)
    log_in(client, f"test.{role.lower()}")
    assert client.get(HOME_PAGES[role]).status_code == 200
    response = client.post("/logout")
    assert goes_to(response, "/login")
    assert b"You are signed out." in client.get("/login").data
    assert goes_to(client.get(HOME_PAGES[role]), "/login")


def test_kim_first_login_must_set_new_password_of_8_characters(client, db,
                                                               kim):
    assert goes_to(log_in(client, "P00001", FAKE_TEMP_PASSWORD), "/portal/")
    # Any other page sends Kim to the change-password page first.
    assert goes_to(client.get("/portal/"), "/change-password")
    assert goes_to(client.get("/patients/"), "/change-password")

    too_short = client.post("/change-password", data={
        "current_password": FAKE_TEMP_PASSWORD,
        "new_password": "Short-7", "confirm_password": "Short-7"})
    assert too_short.status_code == 200
    assert b"at least 8 characters" in too_short.data
    assert goes_to(client.get("/portal/"), "/change-password")

    saved = client.post("/change-password", data={
        "current_password": FAKE_TEMP_PASSWORD,
        "new_password": "Eight-ch", "confirm_password": "Eight-ch"})
    assert goes_to(saved, "/portal/")
    assert client.get("/portal/").status_code == 200
    assert not kim.user.must_change_password
    assert kim.user.check_password("Eight-ch")


# --- Security (Section 7.2, NFR-03) --------------------------------------

@pytest.mark.parametrize("role", ROLES)
def test_temporary_password_opens_only_change_password_page(client, db,
                                                            role):
    make_user(db, role, must_change_password=True)
    log_in(client, f"test.{role.lower()}")
    for path in HOME_PAGES.values():
        assert goes_to(client.get(path), "/change-password")
    assert client.get("/change-password").status_code == 200


def test_no_password_is_stored_as_plain_text(db, kim):
    for role in ROLES:
        make_user(db, role)
    rows = db.session.execute(
        text("SELECT username, password_hash FROM users")).all()
    assert len(rows) == 5
    for username, stored in rows:
        assert stored not in (OWN_PASSWORD, FAKE_TEMP_PASSWORD)
        assert OWN_PASSWORD not in stored
        assert FAKE_TEMP_PASSWORD not in stored
        assert re.match(r"^(scrypt|pbkdf2):", stored), username


def test_form_without_csrf_token_is_refused():
    class WithCsrf(TestConfig):
        WTF_CSRF_ENABLED = True

    app = create_app(WithCsrf)
    with app.app_context():
        make_user(_db, "Receptionist")
        client = app.test_client()
        refused = log_in(client, "test.receptionist")
        assert refused.status_code == 400
        assert goes_to(client.get("/patients/"), "/login")

        # With the token from the page, the same login works.
        page = client.get("/login").get_data(as_text=True)
        token = re.search(r'name="csrf_token" type="hidden" value="([^"]+)"',
                          page).group(1)
        accepted = client.post("/login", data={
            "username": "test.receptionist", "password": OWN_PASSWORD,
            "csrf_token": token})
        assert goes_to(accepted, "/patients/")
        assert client.post("/logout").status_code == 400  # no token
        _db.session.remove()
        _db.drop_all()
        _db.engine.dispose()


def test_deactivated_account_cannot_log_in(client, db):
    user = make_user(db, "Receptionist")
    user.deactivate()
    db.session.commit()
    response = log_in(client, "test.receptionist")
    assert response.status_code == 200
    assert LOGIN_ERROR.encode() in response.data
    assert goes_to(client.get("/patients/"), "/login")


def test_account_deactivated_during_session_is_signed_out(client, db):
    user = make_user(db, "Receptionist")
    log_in(client, "test.receptionist")
    user.deactivate()
    db.session.commit()
    assert goes_to(client.get("/patients/"), "/login")


def test_wrong_password_shows_one_general_error(client, db):
    make_user(db, "Receptionist")
    wrong_password = log_in(client, "test.receptionist", "Wrong-pass-1")
    unknown_user = log_in(client, "nobody.here", "Wrong-pass-1")
    for response in (wrong_password, unknown_user):
        assert response.status_code == 200
        assert LOGIN_ERROR.encode() in response.data
        assert b"Check your records" in response.data
    # Same page either way (apart from the typed username, which stays in
    # its field): it never tells whether the username exists.
    assert (wrong_password.data.replace(b"test.receptionist", b"X")
            == unknown_user.data.replace(b"nobody.here", b"X"))


# --- Role tests (Section 7.2, NFR-04): every page x every role -----------

@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("page_role", ROLES)
def test_page_outside_permission_matrix_returns_403(client, db, role,
                                                    page_role):
    make_user(db, role)
    log_in(client, f"test.{role.lower()}")
    # The Doctor may also search patients (FR-07, US-05).
    allowed = role == page_role or (role, page_role) == ("Doctor",
                                                         "Receptionist")
    expected = 200 if allowed else 403
    assert client.get(HOME_PAGES[page_role]).status_code == expected


@pytest.mark.parametrize("role", ROLES)
def test_root_and_login_page_send_each_role_home(client, db, role):
    make_user(db, role)
    log_in(client, f"test.{role.lower()}")
    assert goes_to(client.get("/"), HOME_PAGES[role])
    assert goes_to(client.get("/login"), HOME_PAGES[role])


# --- Change password for any role (FR-21) and the kiosk cache ------------

def test_any_role_can_change_own_password(client, db):
    make_user(db, "Doctor")
    log_in(client, "test.doctor")
    assert client.get("/change-password").status_code == 200
    response = client.post("/change-password", data={
        "current_password": OWN_PASSWORD, "new_password": NEW_PASSWORD,
        "confirm_password": NEW_PASSWORD})
    assert goes_to(response, "/consultations/today")
    client.post("/logout")
    assert goes_to(log_in(client, "test.doctor", NEW_PASSWORD),
                   "/consultations/today")


@pytest.mark.parametrize("current, new, confirm, message", [
    ("Wrong-pass-1", NEW_PASSWORD, NEW_PASSWORD, b"not your current"),
    (OWN_PASSWORD, NEW_PASSWORD, "Other-pass-1", b"not the same"),
    (OWN_PASSWORD, OWN_PASSWORD, OWN_PASSWORD, b"different from"),
])
def test_change_password_refuses_bad_input(client, db, current, new,
                                           confirm, message):
    user = make_user(db, "Admin")
    log_in(client, "test.admin")
    response = client.post("/change-password", data={
        "current_password": current, "new_password": new,
        "confirm_password": confirm})
    assert response.status_code == 200
    assert message in response.data
    assert user.check_password(OWN_PASSWORD)


def test_portal_pages_are_not_cached_at_the_kiosk(client, db, kim_ready):
    make_user(db, "Receptionist")
    log_in(client, "P00001")
    assert client.get("/portal/").headers["Cache-Control"] == "no-store"
    client.post("/logout")
    log_in(client, "test.receptionist")
    assert "no-store" not in client.get("/patients/").headers.get(
        "Cache-Control", "")


# --- Review fixes ----------------------------------------------------------

def test_change_password_requires_login(client, db):
    """A signed-out user who opens or posts the change-password page is
    sent to the login page (FR-01)."""
    assert goes_to(client.get("/change-password"), "/login")
    response = client.post("/change-password", data={
        "current_password": OWN_PASSWORD, "new_password": NEW_PASSWORD,
        "confirm_password": NEW_PASSWORD})
    assert goes_to(response, "/login")
    assert b"Check your records" in client.get("/login").data


def test_change_password_route_checks_login_itself(app):
    """The route's own check, even if the before-request check were
    missing: no user -> login page (FR-01)."""
    from routes.auth import change_password
    with app.test_request_context("/change-password"):
        response = change_password()  # called directly, no hook runs
    assert goes_to(response, "/login")


def test_temporary_password_still_allows_static_files_and_logout(client,
                                                                 db):
    make_user(db, "Receptionist", must_change_password=True)
    log_in(client, "test.receptionist")
    for path in ("/", "/login", "/dashboard/", "/no-such-page"):
        response = client.get(path, follow_redirects=True)
        assert response.request.path == "/change-password", path
    assert client.get("/static/css/medicore.css").status_code == 200
    assert goes_to(client.post("/logout"), "/login")
    assert goes_to(client.get("/change-password"), "/login")


@pytest.mark.parametrize("case", ["unknown user", "wrong password",
                                  "deactivated"])
def test_every_failed_login_shows_the_same_message(client, db, case):
    user = make_user(db, "Receptionist")
    username, password = "test.receptionist", OWN_PASSWORD
    if case == "unknown user":
        username = "nobody.here"
    elif case == "wrong password":
        password = "Wrong-pass-1"
    else:
        user.deactivate()
        db.session.commit()
    page = log_in(client, username, password).get_data(as_text=True)
    errors = re.findall(r'mc-flash-error" role="alert">\s*<span[^>]*>'
                        r'</span><span>([^<]*)</span>', page)
    assert errors == [LOGIN_ERROR]
    assert goes_to(client.get("/patients/"), "/login")


# --- Layering test (NFR-07, Section 8.1): routes never import models ---

ROUTES_DIR = Path(__file__).resolve().parent.parent / "routes"


def imports_from_models(source):
    """The lines of source that import models (also inside a function)."""
    lines = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom):
            names = [node.module or ""]
        elif isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        else:
            continue
        if any(name == "models" or name.startswith("models.")
               for name in names):
            lines.append(node.lineno)
    return lines


def test_no_file_in_routes_imports_from_models():
    """Calls only go down one layer: routes -> services -> models
    (Figure 5.3). Switched on after Refactorings 1 and 2."""
    files = sorted(ROUTES_DIR.glob("*.py"))
    assert len(files) >= 9  # the 8 blueprints, __init__ and timeline
    offenders = {f.name: imports_from_models(f.read_text(encoding="utf-8"))
                 for f in files}
    assert {name: lines for name, lines in offenders.items() if lines} == {}


def test_layering_check_finds_a_models_import():
    """The check itself works: it finds the 'before' code of Figure 8.4."""
    before = ("from flask import Blueprint\n"
              "from models import Appointment, db\n"
              "def book():\n"
              "    import models.appointment\n")
    assert imports_from_models(before) == [2, 4]
    assert imports_from_models("from services.booking import "
                               "AppointmentService\n") == []


@pytest.mark.parametrize("roles", [(), ("Nurse",), ("Doctor", "doctor")])
def test_require_role_refuses_unknown_role_names(roles):
    """A mistyped role would lock everyone out of a page, so the
    decorator refuses it when the app starts (Refactoring 2)."""
    with pytest.raises(ValueError, match="require_role needs roles"):
        require_role(*roles)
