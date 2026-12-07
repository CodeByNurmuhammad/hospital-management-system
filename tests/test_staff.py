"""US-02 add doctor, US-03 staff accounts (FR-03, FR-04). Increment 0
added the tests for `flask create-admin`."""
import re
from datetime import time

import pytest

from models import Doctor, User
from services.staff import (TEMP_PASSWORD_ALPHABET, StaffError,
                            StaffService)
from seed_fake_data import add_user

OWN_PASSWORD = "Fake-pass-99"
OTHER_ROLES = ("Receptionist", "Doctor", "Patient")


def sign_in(client, db, role, username=None):
    """Make a user of this role who already chose a password, and log in."""
    username = username or f"test.{role.lower()}"
    add_user(db, username, f"Test {role}", role, password=OWN_PASSWORD,
             must_change_password=False)
    db.session.commit()
    client.post("/login", data={"username": username,
                                "password": OWN_PASSWORD})
    return client


def goes_to(response, path):
    return (response.status_code == 302
            and response.headers["Location"].endswith(path))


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


# --- US-02: Admin adds doctors (FR-03) ---------------------------------

DR_LEE = {"name": "Lee Jun-ho", "specialty": "Family medicine",
          "start_time": "09:00", "end_time": "17:00",
          "username": "lee.junho"}


@pytest.fixture
def admin(client, db):
    return sign_in(client, db, "Admin", "admin")


def post_doctor(client, **changes):
    return client.post("/staff/doctors/new", data={**DR_LEE, **changes})


def shown_password(response):
    """The temporary password on the "doctor added" page."""
    boxes = re.findall(r'<dd class="mc-secret mc-mono">([^<]+)</dd>',
                       response.get_data(as_text=True))
    return boxes[1]


def test_admin_adds_dr_lee_and_he_appears_in_booking_list(admin, db):
    response = post_doctor(admin)
    assert response.status_code == 200
    assert b"Lee Jun-ho is added" in response.data

    booking_list = StaffService(db).list_doctors()
    assert [d.name for d in booking_list] == ["Lee Jun-ho"]
    lee = booking_list[0]
    assert lee.specialty == "Family medicine"
    assert (lee.start_time, lee.end_time) == (time(9, 0), time(17, 0))

    page = admin.get("/staff/doctors")
    assert page.status_code == 200
    assert b"Lee Jun-ho" in page.data
    assert "09:00–17:00".encode() in page.data


def test_add_doctor_creates_login_with_temporary_password(admin, db):
    response = post_doctor(admin)
    password = shown_password(response)
    user = User.query.filter_by(username="lee.junho").one()
    assert user.role == "Doctor"
    assert user.name == "Lee Jun-ho"
    assert user.active
    assert user.must_change_password  # FR-21
    assert user.check_password(password)
    assert user.password_hash != password  # only the hash is stored
    assert len(password) >= 8
    assert Doctor.query.filter_by(user_id=user.id).one().specialty == \
        "Family medicine"
    # Shown once: the page must not stay in the browser cache.
    assert response.headers["Cache-Control"] == "no-store"


def test_dr_lee_first_login_must_set_new_password(admin, db):
    password = shown_password(post_doctor(admin))
    admin.post("/logout")

    assert goes_to(admin.post("/login", data={
        "username": "lee.junho", "password": password}),
        "/consultations/today")
    assert goes_to(admin.get("/consultations/today"), "/change-password")
    too_short = admin.post("/change-password", data={
        "current_password": password, "new_password": "Short-7",
        "confirm_password": "Short-7"})
    assert b"at least 8 characters" in too_short.data
    assert goes_to(admin.get("/consultations/today"), "/change-password")

    assert goes_to(admin.post("/change-password", data={
        "current_password": password, "new_password": "Eight-ch",
        "confirm_password": "Eight-ch"}), "/consultations/today")
    assert admin.get("/consultations/today").status_code == 200


def test_doctor_name_of_51_characters_is_refused(admin, db):
    response = post_doctor(admin, name="L" * 51)
    assert response.status_code == 200
    assert b"Name: use 1 to 50 characters." in response.data
    assert Doctor.query.count() == 0
    assert User.query.filter_by(username="lee.junho").count() == 0


def test_doctor_name_of_50_characters_is_accepted(admin, db):
    post_doctor(admin, name="L" * 50)
    assert [d.name for d in StaffService(db).list_doctors()] == ["L" * 50]


def test_empty_doctor_name_is_refused(admin, db):
    response = post_doctor(admin, name="   ")
    assert b"Name: please fill this in." in response.data
    assert Doctor.query.count() == 0
    with pytest.raises(StaffError, match="Name: use 1 to 50"):
        StaffService(db).add_doctor("  ", "Family medicine", time(9, 0),
                                    time(17, 0), "lee.junho")


def test_receptionist_opening_add_doctor_page_gets_403(client, db):
    sign_in(client, db, "Receptionist")
    assert client.get("/staff/doctors/new").status_code == 403


@pytest.mark.parametrize("role", OTHER_ROLES)
@pytest.mark.parametrize("method, path", [
    ("get", "/staff/"), ("get", "/staff/doctors"),
    ("get", "/staff/doctors/new"), ("post", "/staff/doctors/new")])
def test_doctor_pages_return_403_for_other_roles(client, db, role, method,
                                                 path):
    sign_in(client, db, role)
    response = getattr(client, method)(path, data=DR_LEE)
    assert response.status_code == 403
    assert Doctor.query.count() == 0


def test_doctor_pages_need_login(client, db):
    assert goes_to(client.get("/staff/doctors"), "/login")
    assert goes_to(post_doctor(client), "/login")
    assert Doctor.query.count() == 0


@pytest.mark.parametrize("start, end", [("17:00", "09:00"),
                                        ("09:00", "09:00")])
def test_start_time_must_be_before_end_time(admin, db, start, end):
    response = post_doctor(admin, start_time=start, end_time=end)
    assert b"start time must be before the end time" in response.data
    assert Doctor.query.count() == 0
    assert User.query.filter_by(username="lee.junho").count() == 0


@pytest.mark.parametrize("changes, message", [
    ({"specialty": "S" * 51}, b"Specialty: use 1 to 50 characters."),
    ({"username": "lee junho"}, b"Username: no spaces"),
    ({"username": "admin"}, b"Username: admin already exists."),
    ({"start_time": "9 am"}, b"Start time: please fill this in."),
])
def test_add_doctor_refuses_bad_input(admin, db, changes, message):
    response = post_doctor(admin, **changes)
    assert response.status_code == 200
    assert message in response.data
    assert Doctor.query.count() == 0


# --- StaffService (component tests, Section 7.1) -----------------------

def test_add_doctor_service_saves_nothing_when_refused(db):
    service = StaffService(db)
    with pytest.raises(StaffError, match="start time must be before"):
        service.add_doctor("Lee Jun-ho", "Family medicine", time(17, 0),
                           time(9, 0), "lee.junho")
    assert User.query.count() == 0
    assert Doctor.query.count() == 0


def test_add_doctor_trims_spaces(db):
    doctor, _ = StaffService(db).add_doctor(
        "  Lee Jun-ho ", " Family medicine ", time(9, 0), time(17, 0),
        " lee.junho ")
    assert doctor.name == "Lee Jun-ho"
    assert doctor.specialty == "Family medicine"
    assert doctor.user.username == "lee.junho"


def test_temporary_passwords_are_random_and_readable(db):
    service = StaffService(db)
    _, first = service.add_doctor("Lee Jun-ho", "Family medicine",
                                  time(9, 0), time(17, 0), "lee.junho")
    _, second = service.add_doctor("Han Mi-rae", "Pediatrics",
                                   time(10, 0), time(18, 0), "han.mirae")
    assert first != second
    for password in (first, second):
        assert len(password) == 10
        assert set(password) <= set(TEMP_PASSWORD_ALPHABET)
        assert not set(password) & set("0O1lI")


def test_booking_list_is_sorted_and_skips_deactivated_doctors(db):
    service = StaffService(db)
    han, _ = service.add_doctor("Han Mi-rae", "Pediatrics", time(10, 0),
                                time(18, 0), "han.mirae")
    service.add_doctor("Lee Jun-ho", "Family medicine", time(9, 0),
                       time(17, 0), "lee.junho")
    service.add_doctor("Ahn So-yeon", "Dermatology", time(9, 0),
                       time(13, 0), "ahn.soyeon")
    assert [d.name for d in service.list_doctors()] == [
        "Ahn So-yeon", "Han Mi-rae", "Lee Jun-ho"]
    han.user.deactivate()
    db.session.commit()
    assert [d.name for d in service.list_doctors()] == [
        "Ahn So-yeon", "Lee Jun-ho"]


# --- US-03: staff accounts (FR-04) -------------------------------------

SEO = {"name": "Seo Ji-woo", "username": "seo.reception",
       "role": "Receptionist"}


def post_account(client, **changes):
    return client.post("/staff/accounts/new", data={**SEO, **changes})


def test_new_receptionist_logs_in_and_change_password_opens_first(admin,
                                                                  db):
    response = post_account(admin)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    password = shown_password(response)
    admin.post("/logout")

    login = admin.post("/login", data={"username": "seo.reception",
                                       "password": password})
    assert goes_to(login, "/patients/")  # login succeeds
    page = admin.get("/patients/", follow_redirects=True)
    assert page.request.path == "/change-password"
    assert b"Choose your own password" in page.data

    user = User.query.filter_by(username="seo.reception").one()
    assert user.role == "Receptionist"
    assert user.must_change_password
    assert user.password_hash != password


def test_deactivated_receptionist_cannot_log_in_again(admin, db):
    password = shown_password(post_account(admin))
    seo = User.query.filter_by(username="seo.reception").one()
    response = admin.post(f"/staff/accounts/{seo.id}/deactivate")
    assert goes_to(response, "/staff/accounts")
    assert b"Seo Ji-woo is deactivated" in admin.get(
        "/staff/accounts").data
    admin.post("/logout")

    login = admin.post("/login", data={"username": "seo.reception",
                                       "password": password})
    assert login.status_code == 200
    assert b"Username or password is wrong." in login.data
    assert not seo.active


def test_admin_can_add_another_admin(admin, db):
    post_account(admin, name="Choi Da-eun", username="choi.admin",
                 role="Admin")
    user = User.query.filter_by(username="choi.admin").one()
    assert user.role == "Admin"
    assert user.must_change_password


@pytest.mark.parametrize("changes, message", [
    ({"name": "S" * 51}, b"Name: use 1 to 50 characters."),
    ({"name": " "}, b"Name: please fill this in."),
    ({"username": "admin"}, b"Username: admin already exists."),
    ({"role": "Doctor"}, b"Role: choose Receptionist or Admin."),
    ({"role": "Patient"}, b"Role: choose Receptionist or Admin."),
])
def test_add_account_refuses_bad_input(admin, db, changes, message):
    response = post_account(admin, **changes)
    assert response.status_code == 200
    assert message in response.data
    assert User.query.count() == 1  # only the Admin


def test_role_error_is_linked_to_the_list(admin, db):
    """The role error is tied to its list for screen readers (UI review
    finding 6)."""
    page = post_account(admin, role="Doctor").get_data(as_text=True)
    assert '<div class="mc-field-error" id="role-error">Role: choose' in page
    assert 'aria-describedby="role-error"' in page


def test_staff_name_of_50_characters_is_accepted(admin, db):
    post_account(admin, name="S" * 50)
    assert User.query.filter_by(username="seo.reception").one().name == \
        "S" * 50


def test_admin_cannot_deactivate_own_account(admin, db):
    me = User.query.filter_by(username="admin").one()
    response = admin.post(f"/staff/accounts/{me.id}/deactivate",
                          follow_redirects=True)
    assert b"can&#39;t deactivate your own account" in response.data
    assert me.active


def test_deactivating_a_doctor_removes_him_from_the_booking_list(admin,
                                                                 db):
    post_doctor(admin)
    lee = User.query.filter_by(username="lee.junho").one()
    admin.post(f"/staff/accounts/{lee.id}/deactivate")
    assert StaffService(db).list_doctors() == []
    assert not lee.active


def test_deactivate_refuses_patients_and_unknown_ids(admin, db, kim):
    assert admin.post(
        f"/staff/accounts/{kim.user.id}/deactivate").status_code == 404
    assert admin.post("/staff/accounts/999/deactivate").status_code == 404
    assert kim.user.active


def test_accounts_page_lists_staff_not_patients(admin, db, kim):
    post_account(admin)
    page = admin.get("/staff/accounts").get_data(as_text=True)
    assert "Seo Ji-woo" in page and "Test Admin" in page
    assert "Kim Min-jun" not in page


@pytest.mark.parametrize("role", OTHER_ROLES)
@pytest.mark.parametrize("method, path", [
    ("get", "/staff/accounts"), ("get", "/staff/accounts/new"),
    ("post", "/staff/accounts/new"),
    ("post", "/staff/accounts/{admin_id}/deactivate")])
def test_staff_account_pages_return_403_for_other_roles(client, db, role,
                                                        method, path):
    other_admin = add_user(db, "other.admin", "Oh Ha-na", "Admin")
    db.session.commit()
    sign_in(client, db, role)
    response = getattr(client, method)(
        path.format(admin_id=other_admin.id), data=SEO)
    assert response.status_code == 403
    assert other_admin.active
    assert User.query.filter_by(username="seo.reception").count() == 0
