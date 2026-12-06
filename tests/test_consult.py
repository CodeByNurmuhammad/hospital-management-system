"""US-08 today's list (FR-13) and US-09 history and record visit
(FR-14, FR-15). Increment 0 adds tests for
Consultation.add_prescription() and Prescription.is_current()."""
import time
from datetime import date, datetime, timedelta

import pytest

from models import Patient
from services import clock
from services.booking import AppointmentService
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
