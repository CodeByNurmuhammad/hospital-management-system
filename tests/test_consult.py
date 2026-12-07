"""US-08 today's list (FR-13) and US-09 history and record visit
(FR-14, FR-15). Increment 0 adds tests for
Consultation.add_prescription() and Prescription.is_current()."""
import time
from datetime import date, datetime, timedelta

import pytest

from models import Appointment, Consultation, Patient
from services import clock
from services.booking import AppointmentService
from services.consultation import ConsultationError, ConsultationService
from services.staff import StaffService
from seed_fake_data import add_appointment, add_consultation, seed_patients


@pytest.fixture
def visit(db, kim, dr_lee):
    appointment = add_appointment(db, kim, dr_lee,
                                  datetime(2026, 12, 7, 10, 0),
                                  status="Completed")
    return add_consultation(db, appointment, "Common cold", "Rest well")


def test_add_prescription(db, visit):
    line = visit.add_prescription("Paracetamol 500 mg", "1 tablet 3x a day",
                                  5)
    db.session.flush()
    assert visit.prescriptions == [line]
    assert line.consultation_id == visit.id


@pytest.mark.parametrize("today, expected", [
    (date(2026, 12, 6), False),   # before the visit
    (date(2026, 12, 7), True),    # day 1 is the visit day
    (date(2026, 12, 11), True),   # day 5
    (date(2026, 12, 12), False),  # day 6: finished
])
def test_is_current_counts_visit_day_as_day_one(db, visit, today, expected):
    line = visit.add_prescription("Paracetamol 500 mg", "1 tablet", 5)
    db.session.flush()
    assert line.is_current(today) is expected


# --- US-08: the doctor's list for today (FR-13) -------------------------
#
# "Now" is fixed at Thursday 10 Dec 2026, 08:00 KST.

NOW = datetime(2026, 12, 10, 8, 0)


def today_at(hour, minute=0):
    return NOW.replace(hour=hour, minute=minute)


@pytest.fixture
def fixed_now(monkeypatch):
    monkeypatch.setattr(clock, "now_kst", lambda: NOW)
    return NOW


@pytest.fixture
def as_doctor(fixed_now, client, db):
    """as_doctor(dr_lee) logs the test client in as that doctor."""
    def _as_doctor(doctor):
        doctor.user.set_password("Fake-pass-99")
        doctor.user.must_change_password = False
        db.session.commit()
        client.post("/login", data={"username": doctor.user.username,
                                    "password": "Fake-pass-99"})
        return client
    return _as_doctor


def rows(page):
    """The patient names in the table, top to bottom."""
    return [line.strip()[4:-5] for line in page.splitlines()
            if line.strip().startswith("<td>")]


def test_doctor_sees_only_own_appointments_sorted(as_doctor, db, dr_lee,
                                                  dr_han, kim, park):
    """Given Dr. Lee has 2 appointments today and Dr. Han has 1, when
    Dr. Lee opens the list, then only his 2 are shown, sorted by time
    (US-08, FR-13)."""
    add_appointment(db, park, dr_lee, today_at(14))
    add_appointment(db, kim, dr_lee, today_at(9, 30))
    han_visit = add_appointment(db, kim, dr_han, today_at(11))
    response = as_doctor(dr_lee).get("/consultations/today")
    page = response.get_data(as_text=True)
    assert response.status_code == 200
    assert rows(page) == ["Kim Min-jun", "Park Seo-yeon"]
    assert "09:30–10:00" in page and "14:00–14:30" in page
    assert han_visit.start.strftime("%H:%M") + "–" not in page
    assert "2 appointments booked" in page


def test_today_list_shows_booked_only_and_today_only(as_doctor, db, dr_lee,
                                                     kim, park):
    """Completed and Cancelled visits, and other days, are not on the
    list (decision 1)."""
    add_appointment(db, kim, dr_lee, today_at(9), status="Completed")
    add_appointment(db, park, dr_lee, today_at(10), status="Cancelled")
    add_appointment(db, kim, dr_lee, today_at(11) - timedelta(days=1))
    add_appointment(db, park, dr_lee, today_at(11) + timedelta(days=1))
    add_appointment(db, kim, dr_lee, today_at(15, 45), 45)
    page = as_doctor(dr_lee).get("/consultations/today").get_data(
        as_text=True)
    assert rows(page) == ["Kim Min-jun"]
    assert "15:45–16:30" in page
    assert "1 appointment booked" in page


def test_today_list_timeline_and_now_line(as_doctor, db, dr_lee, kim,
                                          monkeypatch):
    """One timeline column, the doctor's own; the copper line at now."""
    add_appointment(db, kim, dr_lee, today_at(10), 60)
    # Clock first, then log in (or the idle logout ends the session).
    monkeypatch.setattr(clock, "now_kst", lambda: today_at(9, 15))
    page = as_doctor(dr_lee).get("/consultations/today").get_data(
        as_text=True)
    assert page.count('class="mc-tl-col"') == 1
    assert "Lee Jun-ho" in page
    assert "top: 96px; height: 96px" in page  # 10:00, 60 min
    assert 'class="mc-tl-now" style="top: 24px"' in page  # 09:15


def test_today_list_has_no_now_line_before_hours(as_doctor, db, dr_lee):
    page = as_doctor(dr_lee).get("/consultations/today").get_data(
        as_text=True)
    assert "mc-tl-now" not in page  # 08:00 is before 09:00


def test_today_list_empty(as_doctor, db, dr_lee):
    page = as_doctor(dr_lee).get("/consultations/today").get_data(
        as_text=True)
    assert "No more appointments today." in page


def test_empty_today_list_says_so_above_the_timeline(as_doctor, db,
                                                     dr_lee):
    """An empty day is told first, not below an empty timeline (UI review
    finding 8)."""
    page = as_doctor(dr_lee).get("/consultations/today").get_data(
        as_text=True)
    assert (page.index("No more appointments today.")
            < page.index('class="mc-timeline"'))


def test_doctor_account_without_doctor_record_sees_empty_list(fixed_now,
                                                              sign_in,
                                                              db):
    page = sign_in("Doctor").get("/consultations/today").get_data(
        as_text=True)
    assert "No more appointments today." in page
    assert "mc-timeline" not in page


@pytest.mark.parametrize("role", ["Receptionist", "Admin", "Patient"])
def test_today_list_returns_403_for_other_roles(fixed_now, sign_in, db,
                                                role):
    """Only a Doctor has a today list (Section 3.2, FR-02)."""
    assert sign_in(role).get("/consultations/today").status_code == 403


def test_todays_list_component(db, dr_lee, dr_han, kim, park):
    """AppointmentService.todays_list(doctor, today) (Section 6.1)."""
    late = add_appointment(db, kim, dr_lee, today_at(16))
    early = add_appointment(db, park, dr_lee, today_at(9))
    add_appointment(db, kim, dr_han, today_at(12))
    add_appointment(db, park, dr_lee, today_at(12), status="Completed")
    service = AppointmentService(db)
    assert service.todays_list(dr_lee, NOW.date()) == [early, late]
    assert service.todays_list(dr_lee, NOW.date() + timedelta(days=1)) == []
    assert service.todays_list(None, NOW.date()) == []


def test_doctor_for(db, dr_lee):
    staff = StaffService(db)
    assert staff.doctor_for(dr_lee.user) == dr_lee
    assert staff.doctor_for(None) is None


def test_today_list_takes_at_most_2_seconds_with_5000_patients(as_doctor,
                                                               db, dr_lee):
    """NFR-06: one timed today list with the 5,000-patient seed."""
    seed_patients(db, count=5000)
    patients = Patient.query.order_by(Patient.id.desc()).limit(16).all()
    for i, patient in enumerate(patients):  # a full day, 09:00-17:00
        add_appointment(db, patient, dr_lee,
                        today_at(9) + timedelta(minutes=30 * i))
    client = as_doctor(dr_lee)
    started = time.perf_counter()
    response = client.get("/consultations/today")
    elapsed = time.perf_counter() - started
    assert response.status_code == 200
    assert len(rows(response.get_data(as_text=True))) == 16
    assert elapsed <= 2.0, f"today list took {elapsed:.2f} s"


# --- US-09: history and record visit (FR-14, FR-15) ---------------------

def record_form(diagnosis="Common cold", notes="Rest well", rx=()):
    """The record-visit form; rx is a list of (medicine, dose, days)."""
    data = {"diagnosis": diagnosis, "notes": notes}
    for n, (medicine, dose, days) in enumerate(rx, start=1):
        data.update({f"medicine_{n}": medicine, f"dose_{n}": dose,
                     f"days_{n}": days})
    return data


def status_of(db, appointment):
    return db.session.get(Appointment, appointment.id).status


def test_history_newest_first(as_doctor, db, dr_lee, dr_han, kim):
    """Given Kim has 2 past consultations, when Dr. Lee opens his history
    (Kim need not be Dr. Lee's patient), then the newest is first
    (US-09, FR-14)."""
    older = add_appointment(db, kim, dr_han, datetime(2026, 11, 2, 10, 0),
                            status="Completed")
    newer = add_appointment(db, kim, dr_han, datetime(2026, 12, 1, 11, 0),
                            status="Completed")
    add_consultation(db, older, "Sore throat", "",
                     [("Ibuprofen 200 mg", "1 tablet 3x a day", 3)])
    add_consultation(db, newer, "Common cold", "Rest well")
    response = as_doctor(dr_lee).get(f"/consultations/patients/{kim.id}"
                                     "/history")
    page = response.get_data(as_text=True)
    assert response.status_code == 200
    assert page.index("Common cold") < page.index("Sore throat")
    assert "Tue 1 Dec 2026 · 11:00" in page
    assert "Ibuprofen 200 mg, 1 tablet 3x a day" in page
    assert "Han Mi-rae" in page


def test_history_without_consultations(as_doctor, db, dr_lee, kim):
    page = as_doctor(dr_lee).get(f"/consultations/patients/{kim.id}"
                                 "/history").get_data(as_text=True)
    assert "No consultations yet." in page


def test_record_own_booked_visit_today_completes_it(as_doctor, db, dr_lee,
                                                    kim):
    """Given Dr. Lee's own Booked appointment today, when he saves
    diagnosis and prescription, then the appointment becomes Completed
    (US-09, FR-15)."""
    visit = add_appointment(db, kim, dr_lee, today_at(10))
    client = as_doctor(dr_lee)
    page = client.get(f"/consultations/{visit.id}/record").get_data(
        as_text=True)
    assert "Record visit: Kim Min-jun" in page
    assert page.count('name="medicine_') == 5
    response = client.post(f"/consultations/{visit.id}/record",
                           data=record_form(rx=[
                               ("Paracetamol 500 mg", "1 tablet 3x a day",
                                "5"),
                               ("", "", ""),  # an empty row is skipped
                               ("Vitamin C", "1 a day", "10")]))
    assert response.headers["Location"].endswith("/consultations/today")
    assert status_of(db, visit) == "Completed"
    [consultation] = Consultation.query.all()
    assert (consultation.appointment_id, consultation.diagnosis,
            consultation.notes) == (visit.id, "Common cold", "Rest well")
    assert [(p.medicine, p.dose, p.days)
            for p in consultation.prescriptions] == [
        ("Paracetamol 500 mg", "1 tablet 3x a day", 5),
        ("Vitamin C", "1 a day", 10)]
    today = client.get(response.headers["Location"]).get_data(as_text=True)
    assert ("Visit recorded: Kim Min-jun, 10:00–10:30. The appointment is "
            "Completed.") in today
    assert rows(today) == []  # Booked only (decision 1)


def test_record_without_prescription(as_doctor, db, dr_lee, kim):
    visit = add_appointment(db, kim, dr_lee, today_at(10))
    as_doctor(dr_lee).post(f"/consultations/{visit.id}/record",
                           data=record_form(notes=""))
    [consultation] = Consultation.query.all()
    assert consultation.prescriptions == [] and consultation.notes == ""
    assert status_of(db, visit) == "Completed"


def test_record_refused_for_another_doctors_appointment(as_doctor, db,
                                                        dr_lee, dr_han,
                                                        kim):
    """Given a Booked appointment of Dr. Han, when Dr. Lee tries to
    complete it, then it is refused (US-09): HTTP 403, because recording
    is only for the doctor's own appointments (Section 3.2, decision
    53)."""
    visit = add_appointment(db, kim, dr_han, today_at(10))
    client = as_doctor(dr_lee)
    path = f"/consultations/{visit.id}/record"
    assert client.get(path).status_code == 403
    assert client.post(path, data=record_form()).status_code == 403
    assert status_of(db, visit) == "Booked"
    assert Consultation.query.count() == 0


def test_record_refused_on_another_day(as_doctor, db, dr_lee, kim):
    """Given an appointment on another day, when Dr. Lee tries to
    complete it, then it is refused (US-09, FR-15)."""
    tomorrow = add_appointment(db, kim, dr_lee,
                               today_at(10) + timedelta(days=1))
    yesterday = add_appointment(db, kim, dr_lee,
                                today_at(10) - timedelta(days=1))
    client = as_doctor(dr_lee)
    for visit, day in ((tomorrow, "Fri 11 Dec 2026"),
                       (yesterday, "Wed 9 Dec 2026")):
        response = client.post(f"/consultations/{visit.id}/record",
                               data=record_form())
        assert response.headers["Location"].endswith("/consultations/today")
        page = client.get(response.headers["Location"]).get_data(
            as_text=True)
        assert f"A visit is recorded on its own date ({day})." in page
        assert status_of(db, visit) == "Booked"
    assert Consultation.query.count() == 0


@pytest.mark.parametrize("status", ["Completed", "Cancelled"])
def test_record_refused_unless_booked(as_doctor, db, dr_lee, kim, status):
    """Completed and Cancelled are final (FR-15, A6)."""
    visit = add_appointment(db, kim, dr_lee, today_at(10), status=status)
    client = as_doctor(dr_lee)
    response = client.get(f"/consultations/{visit.id}/record")
    page = client.get(response.headers["Location"]).get_data(as_text=True)
    assert f"This appointment is {status} and can&#39;t be recorded." in page
    assert status_of(db, visit) == status


@pytest.mark.parametrize("form, message", [
    (record_form(diagnosis="  "), "Diagnosis: please fill this in."),
    (record_form(rx=[("Paracetamol 500 mg", "", "5")]),
     "Prescription 1, dose: please fill this in."),
    (record_form(rx=[("", "", ""), ("Vitamin C", "1 a day", "0")]),
     "Prescription 2, days: use a whole number from 1 to 365."),
    (record_form(rx=[("Vitamin C", "1 a day", "abc")]),
     "Prescription 1, days: use a whole number from 1 to 365."),
])
def test_record_form_names_each_wrong_field(as_doctor, db, dr_lee, kim,
                                            form, message):
    visit = add_appointment(db, kim, dr_lee, today_at(10))
    response = as_doctor(dr_lee).post(f"/consultations/{visit.id}/record",
                                      data=form)
    assert response.status_code == 200
    assert message in response.get_data(as_text=True)
    assert status_of(db, visit) == "Booked"
    assert Consultation.query.count() == 0


def test_today_list_links_to_history_and_record(as_doctor, db, dr_lee, kim):
    visit = add_appointment(db, kim, dr_lee, today_at(10))
    page = as_doctor(dr_lee).get("/consultations/today").get_data(
        as_text=True)
    assert f"/consultations/patients/{kim.id}/history" in page
    assert f"/consultations/{visit.id}/record" in page


def test_unknown_patient_or_appointment_is_404(as_doctor, db, dr_lee):
    client = as_doctor(dr_lee)
    assert client.get("/consultations/patients/999/history"
                      ).status_code == 404
    assert client.get("/consultations/999/record").status_code == 404


@pytest.mark.parametrize("role", ["Receptionist", "Admin", "Patient"])
def test_history_and_record_return_403_for_other_roles(fixed_now, sign_in,
                                                       db, dr_lee, kim,
                                                       role):
    """Given a Receptionist (or Admin, or Patient) is logged in, when the
    user opens a consultation diagnosis, then HTTP 403 is returned
    (US-09, Section 3.2)."""
    visit = add_appointment(db, kim, dr_lee, today_at(10))
    add_consultation(db, add_appointment(db, kim, dr_lee,
                                         datetime(2026, 12, 1, 10, 0),
                                         status="Completed"),
                     "Common cold")
    db.session.commit()
    client = sign_in(role)
    history = client.get(f"/consultations/patients/{kim.id}/history")
    assert history.status_code == 403
    assert b"Common cold" not in history.data
    path = f"/consultations/{visit.id}/record"
    assert client.get(path).status_code == 403
    assert client.post(path, data=record_form()).status_code == 403
    assert status_of(db, visit) == "Booked"


# --- ConsultationService (component tests, Section 7.1) -----------------

def test_record_visit_component(db, dr_lee, dr_han, kim):
    service = ConsultationService(db)
    today = NOW.date()
    own = add_appointment(db, kim, dr_lee, today_at(10))
    hans = add_appointment(db, kim, dr_han, today_at(11))
    later = add_appointment(db, kim, dr_lee, today_at(10)
                            + timedelta(days=7))
    with pytest.raises(ConsultationError, match="another doctor"):
        service.record_visit(dr_lee, hans, today, "Cold")
    with pytest.raises(ConsultationError, match="its own date"):
        service.record_visit(dr_lee, later, today, "Cold")
    with pytest.raises(ConsultationError, match="another doctor"):
        service.record_visit(None, own, today, "Cold")
    consultation = service.record_visit(
        dr_lee, own, today, " Cold ", " ", [("Vitamin C", "1 a day", 365)])
    assert (consultation.diagnosis, consultation.notes) == ("Cold", "")
    assert own.status == "Completed"
    with pytest.raises(ConsultationError, match="Completed"):
        service.record_visit(dr_lee, own, today, "Cold")
    assert service.history(kim) == [consultation]


def test_clean_limits_and_every_error_at_once(db):
    service = ConsultationService(db)
    with pytest.raises(ConsultationError) as error:
        service.clean("x" * 1001, "y" * 2001,
                      [("m" * 101, "d" * 101, "366"), ("", "1 a day", "")])
    assert error.value.errors == [
        "Diagnosis: use at most 1000 characters.",
        "Notes: use at most 2000 characters.",
        "Prescription 1, medicine: use at most 100 characters.",
        "Prescription 1, dose: use at most 100 characters.",
        "Prescription 1, days: use a whole number from 1 to 365.",
        "Prescription 2, medicine: please fill this in.",
        "Prescription 2, days: use a whole number from 1 to 365.",
    ]
    assert service.clean("x" * 1000, "y" * 2000,
                         [("m" * 100, "d" * 100, "1")]) == (
        "x" * 1000, "y" * 2000, [("m" * 100, "d" * 100, 1)])
