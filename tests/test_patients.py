"""US-04 register patient, US-05 search and edit (FR-05 to FR-08).
Increment 0 added tests for the seed helpers and Patient.history()."""
import re
from datetime import date, datetime, timedelta

import pytest

import routes.patients
from models import Patient, User
from seed_fake_data import (add_appointment, add_consultation,
                            fake_korean_name, seed_patients)
from services import clock
from services.patients import (DuplicatePatient, PatientError,
                               PatientService)

OTHER_THAN_RECEPTION = ("Admin", "Doctor", "Patient")


def test_add_patient_gives_number_and_portal_login(kim):
    assert kim.patient_number == "P00001"
    assert kim.name == "Kim Min-jun"
    assert kim.user.username == "P00001"
    assert kim.user.role == "Patient"
    assert kim.user.must_change_password


def test_patient_numbers_count_up(kim, park):
    assert park.patient_number == "P00002"


def test_history_is_newest_first(db, kim, dr_lee):
    older = add_appointment(db, kim, dr_lee, datetime(2026, 11, 2, 9, 0),
                            status="Completed")
    newer = add_appointment(db, kim, dr_lee, datetime(2026, 12, 1, 9, 0),
                            status="Completed")
    first = add_consultation(db, older, "Common cold")
    second = add_consultation(db, newer, "Sore throat")
    assert kim.history() == [second, first]


def test_history_shows_only_own_consultations(db, kim, park, dr_lee):
    visit = add_appointment(db, park, dr_lee, datetime(2026, 12, 1, 9, 0),
                            status="Completed")
    add_consultation(db, visit, "Back pain")
    assert kim.history() == []


def test_seed_patients_is_fake_and_repeatable(db):
    patients = seed_patients(db, count=20)
    assert Patient.query.count() == 20
    assert patients[-1].patient_number == "P00020"
    hashes = {user.password_hash for user in User.query}
    assert len(hashes) == 1  # one shared fake temporary-password hash
    assert all(p.phone.startswith("010-") for p in patients)
    assert all(p.birth_date < date(2025, 1, 1) for p in patients)


def test_fake_names_never_use_the_live_demo_patient():
    import random
    rng = random.Random(1)
    names = {fake_korean_name(rng) for _ in range(5000)}
    assert "Kim Min-jun" not in names


# --- US-04: register a new patient (FR-05, FR-06) ----------------------

KIM = {"name": "Kim Min-jun", "birth_date": "1990-03-14",
       "phone": "010-1234-5678", "gender": "Male", "address": ""}


@pytest.fixture
def reception(sign_in):
    return sign_in("Receptionist")


def post_patient(client, **changes):
    return client.post("/patients/new", data={**KIM, **changes})


def test_gender_error_is_linked_to_the_list(reception, db, monkeypatch):
    """The gender error is tied to its list for screen readers (UI review
    finding 6). The list only offers valid values, so the service's
    gender error is simulated here."""
    def refuse(*args, **kwargs):
        raise PatientError({"gender": "Gender: choose Female, Male or "
                                      "leave it empty."})
    monkeypatch.setattr(routes.patients.patients, "register", refuse)
    page = post_patient(reception).get_data(as_text=True)
    assert ('<div class="mc-field-error" id="gender-error">Gender: choose'
            in page)
    assert 'aria-describedby="gender-error"' in page


def slip_boxes(response):
    """[patient number, temporary password] from the welcome slip."""
    return re.findall(r'<dd class="mc-secret mc-mono">([^<]+)</dd>',
                      response.get_data(as_text=True))


def test_register_kim_gives_number_and_portal_login(reception, db):
    response = post_patient(reception)
    assert response.status_code == 200
    number, password = slip_boxes(response)
    assert number == "P00001"

    kim = Patient.query.filter_by(patient_number="P00001").one()
    assert kim.name == "Kim Min-jun"
    assert kim.birth_date == date(1990, 3, 14)
    assert kim.phone == "010-1234-5678"
    assert kim.user.username == "P00001"  # A1: number = username
    assert kim.user.role == "Patient"
    assert kim.user.must_change_password  # FR-21
    assert kim.user.check_password(password)
    assert kim.user.password_hash != password
    assert b"Keep this private" in response.data  # the printed slip
    assert response.headers["Cache-Control"] == "no-store"


def test_kim_logs_in_with_the_slip_and_must_change_password(reception, db):
    _, password = slip_boxes(post_patient(reception))
    reception.post("/logout")
    reception.post("/login", data={"username": "P00001",
                                   "password": password})
    response = reception.get("/portal/")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/change-password")


def test_empty_phone_is_refused_and_named(reception, db):
    response = post_patient(reception, phone="")
    assert response.status_code == 200
    assert b"Phone: please fill this in." in response.data
    assert Patient.query.count() == 0
    assert User.query.filter_by(role="Patient").count() == 0


@pytest.mark.parametrize("changes, message", [
    ({"name": "K" * 51}, b"Name: use 1 to 50 characters."),
    ({"birth_date": "FUTURE"}, b"Date of birth: can&#39;t be in the future."),
    ({"phone": "01012345678"}, b"Phone: use the form 010-XXXX-XXXX."),
    ({"phone": "011-1234-5678"}, b"Phone: use the form 010-XXXX-XXXX."),
    ({"phone": "010-123-5678"}, b"Phone: use the form 010-XXXX-XXXX."),
])
def test_wrong_field_is_refused_and_named(reception, db, changes, message):
    if changes.get("birth_date") == "FUTURE":
        changes["birth_date"] = (clock.today_kst()
                                 + timedelta(days=1)).isoformat()
    response = post_patient(reception, **changes)
    assert response.status_code == 200
    assert message in response.data
    assert Patient.query.count() == 0


def test_every_wrong_field_is_named_at_once(reception, db):
    response = post_patient(reception, name="", birth_date="", phone="")
    for field in (b"Name: please fill this in.",
                  b"Date of birth: please fill this in.",
                  b"Phone: please fill this in."):
        assert field in response.data


def test_same_name_birth_date_and_phone_shows_duplicate_warning(reception,
                                                                db):
    post_patient(reception)
    response = post_patient(reception)
    assert response.status_code == 200
    assert b"Possible duplicate." in response.data
    assert b"P00001" in response.data
    assert b"Save anyway" in response.data
    assert Patient.query.count() == 1  # nothing saved yet


def test_save_anyway_registers_the_second_patient(reception, db):
    post_patient(reception)
    response = post_patient(reception, save_anyway="y")
    assert slip_boxes(response)[0] == "P00002"
    assert Patient.query.count() == 2


@pytest.mark.parametrize("role", OTHER_THAN_RECEPTION)
@pytest.mark.parametrize("method", ["get", "post"])
def test_register_page_returns_403_for_other_roles(sign_in, db, role,
                                                   method):
    client = sign_in(role)
    response = getattr(client, method)("/patients/new", data=KIM)
    assert response.status_code == 403
    assert Patient.query.count() == 0


# --- PatientService.register (component tests) -------------------------

def test_birth_date_today_is_allowed(db):
    patient, _ = PatientService(db).register("Kim Min-jun",
                                             clock.today_kst(),
                                             "010-1234-5678")
    assert patient.patient_number == "P00001"


def test_register_trims_and_keeps_optional_fields_empty(db):
    patient, _ = PatientService(db).register(
        "  Kim Min-jun ", date(1990, 3, 14), " 010-1234-5678 ", "", "  ")
    assert patient.name == "Kim Min-jun"
    assert patient.phone == "010-1234-5678"
    assert patient.gender is None
    assert patient.address is None


@pytest.mark.parametrize("gender, address, field", [
    ("Other", None, "gender"), (None, "A" * 201, "address")])
def test_register_refuses_wrong_optional_fields(db, gender, address, field):
    with pytest.raises(PatientError) as refused:
        PatientService(db).register("Kim Min-jun", date(1990, 3, 14),
                                    "010-1234-5678", gender, address)
    assert list(refused.value.errors) == [field]
    assert User.query.count() == 0


def test_numbers_continue_after_seeded_patients(db, kim, park):
    patient, _ = PatientService(db).register(
        "Choi Yu-na", date(2001, 5, 5), "010-5555-6666")
    assert patient.patient_number == "P00003"


def test_duplicate_is_raised_with_the_matching_patients(db, kim):
    with pytest.raises(DuplicatePatient) as duplicate:
        PatientService(db).register("Kim Min-jun", date(1990, 3, 14),
                                    "010-1234-5678")
    assert duplicate.value.matches == [kim]
    # Same name and phone, other birth date: not a duplicate.
    other, _ = PatientService(db).register("Kim Min-jun", date(1991, 3, 14),
                                           "010-1234-5678")
    assert other.patient_number == "P00002"


# --- US-05: search, view and edit (FR-07, FR-08) -----------------------

def names_listed(response):
    return re.findall(r"<td>([^<]+)</td>", response.get_data(as_text=True))


def test_search_results_table_has_a_caption(reception, kim):
    """Screen readers hear what the table lists, like on the day pages
    (UI review finding 17)."""
    page = reception.get("/patients/?q=Min").get_data(as_text=True)
    assert ('<caption class="visually-hidden">Patients matching “Min”'
            '</caption>') in page


def test_staff_top_bar_has_no_second_clinic_name(reception):
    """The clinic name is in the sidebar logo only; the top bar shows the
    date, the time and the user (UI review finding 16)."""
    page = reception.get("/patients/").get_data(as_text=True)
    top_bar = re.search(r'<header class="mc-topbar">.*?</header>', page,
                        re.S).group(0)
    assert "Dong-Eui Community Clinic" not in top_bar
    assert "KST" in top_bar and "Test Receptionist" in top_bar
    assert "Dong-Eui Community Clinic" in page  # the sidebar logo


def test_search_min_lists_kim(reception, kim, park):
    response = reception.get("/patients/?q=Min")
    assert response.status_code == 200
    assert names_listed(response) == ["Kim Min-jun"]


def test_doctor_can_search_patients_but_not_open_details(sign_in, kim):
    client = sign_in("Doctor")
    response = client.get("/patients/?q=Min")
    assert names_listed(response) == ["Kim Min-jun"]
    assert b'href="/patients/1"' not in response.data  # no details link
    # ...but a link to the history (US-09, FR-14).
    assert b'href="/consultations/patients/1/history"' in response.data
    assert client.get(f"/patients/{kim.id}").status_code == 403


@pytest.mark.parametrize("text", ["kim", "MIN-JUN", "1234-5678",
                                  "010-1234-5678", "01012345678", "5678"])
def test_search_by_part_of_name_or_phone(reception, kim, park, text):
    assert names_listed(reception.get(f"/patients/?q={text}")) == \
        ["Kim Min-jun"]


@pytest.mark.parametrize("text", ["", "   ", "%", "_", "Lee"])
def test_search_without_a_match_lists_nobody(reception, kim, park, text):
    assert names_listed(reception.get("/patients/", query_string={
        "q": text})) == []


def test_search_shows_the_first_50(reception, db):
    seed_patients(db, count=60)
    response = reception.get("/patients/?q=010-")
    assert len(names_listed(response)) == 50
    assert b"Showing the first 50 patients" in response.data
    found, more = PatientService(db).search("010-")
    assert len(found) == 50 and more


def test_search_is_sorted_by_name(reception, db, kim, park):
    PatientService(db).register("Ahn Ji-min", date(2000, 1, 1),
                                "010-7777-1234")
    assert names_listed(reception.get("/patients/?q=1234")) == [
        "Ahn Ji-min", "Kim Min-jun"]


def test_receptionist_views_patient_details(reception, kim):
    response = reception.get(f"/patients/{kim.id}")
    assert response.status_code == 200
    for value in (b"P00001", b"Kim Min-jun", b"1990-03-14",
                  b"010-1234-5678"):
        assert value in response.data


def test_edit_kim_phone_then_new_phone_is_shown(reception, kim):
    response = reception.post(f"/patients/{kim.id}/edit", data={
        **KIM, "phone": "010-9999-8888"})
    assert response.status_code == 302
    page = reception.get(response.headers["Location"])
    assert b"010-9999-8888" in page.data
    assert b"010-1234-5678" not in page.data
    assert b"The details are saved." in page.data
    assert names_listed(reception.get("/patients/?q=9999-8888")) == \
        ["Kim Min-jun"]
    assert kim.user.username == "P00001"  # number and login unchanged


def test_edit_form_starts_with_the_current_details(reception, kim):
    page = reception.get(f"/patients/{kim.id}/edit")
    assert b'value="010-1234-5678"' in page.data
    assert b'value="1990-03-14"' in page.data


@pytest.mark.parametrize("changes, message", [
    ({"phone": "010-99998888"}, b"Phone: use the form 010-XXXX-XXXX."),
    ({"name": "K" * 51}, b"Name: use 1 to 50 characters."),
    ({"birth_date": ""}, b"Date of birth: please fill this in."),
])
def test_edit_refuses_wrong_fields(reception, kim, changes, message):
    response = reception.post(f"/patients/{kim.id}/edit",
                              data={**KIM, **changes})
    assert response.status_code == 200
    assert message in response.data
    assert kim.phone == "010-1234-5678"
    assert kim.name == "Kim Min-jun"


def test_edit_into_a_duplicate_warns_first(reception, kim, park):
    response = reception.post(f"/patients/{park.id}/edit", data=KIM)
    assert b"Possible duplicate." in response.data
    assert park.name == "Park Seo-yeon"
    response = reception.post(f"/patients/{park.id}/edit",
                              data={**KIM, "save_anyway": "y"})
    assert response.status_code == 302
    assert park.name == "Kim Min-jun"


def test_unknown_patient_is_404(reception, db):
    assert reception.get("/patients/999").status_code == 404
    assert reception.get("/patients/999/edit").status_code == 404


@pytest.mark.parametrize("role", ("Admin", "Patient"))
def test_search_returns_403_for_admin_and_patient(sign_in, kim, role):
    assert sign_in(role).get("/patients/?q=Min").status_code == 403


@pytest.mark.parametrize("role", OTHER_THAN_RECEPTION)
@pytest.mark.parametrize("method, path", [
    ("get", "/patients/{id}"), ("get", "/patients/{id}/edit"),
    ("post", "/patients/{id}/edit")])
def test_view_and_edit_return_403_for_other_roles(sign_in, kim, role,
                                                  method, path):
    client = sign_in(role)
    response = getattr(client, method)(path.format(id=kim.id),
                                       data={**KIM, "phone": "010-0000-0000"})
    assert response.status_code == 403
    assert kim.phone == "010-1234-5678"


def test_search_of_5000_patients_takes_at_most_2_seconds(reception, db):
    """NFR-06: one timed search with the 5,000-patient seed."""
    import time
    seed_patients(db, count=5000)
    started = time.perf_counter()
    response = reception.get("/patients/?q=Min")
    elapsed = time.perf_counter() - started
    assert response.status_code == 200
    assert elapsed <= 2.0, f"search took {elapsed:.2f} s"
