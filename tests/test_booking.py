"""US-06 booking, US-07 cancel, US-08 today's list (FR-09 to FR-13).
The 7 US-06 tests are written test-first in Increment 3. Increment 0
adds tests for the clock, the SQLite set-up and the Appointment and
Doctor model methods."""
import contextvars
import re
import threading
import time
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import event

from app import create_app
from config import TestConfig
from models import Appointment, Patient
from models import db as _db
from services import clock
from services.booking import AppointmentService, BookingError
from seed_fake_data import (add_appointment, add_doctor, add_patient,
                            add_user, seed_patients)

MON = datetime(2026, 12, 7)  # a Monday


def at(hour, minute=0):
    return MON.replace(hour=hour, minute=minute)


def test_now_kst_is_utc_plus_nine():
    utc_now = datetime.now(timezone.utc).replace(tzinfo=None)
    difference = clock.now_kst() - utc_now
    assert abs(difference - timedelta(hours=9)) < timedelta(seconds=5)
    assert clock.now_kst().tzinfo is None


def test_today_kst_follows_a_replaced_now(monkeypatch):
    monkeypatch.setattr(clock, "now_kst", lambda: at(23, 59))
    assert clock.today_kst() == MON.date()


def test_every_transaction_starts_with_begin_immediate(db):
    statements = []

    def record(conn, cursor, statement, *args):
        statements.append(statement)

    event.listen(db.engine, "before_cursor_execute", record)
    try:
        db.session.execute(db.text("SELECT 1"))
        db.session.commit()
    finally:
        event.remove(db.engine, "before_cursor_execute", record)
    assert statements[0] == "BEGIN IMMEDIATE"


def test_foreign_keys_are_enforced(db):
    assert db.session.execute(db.text("PRAGMA foreign_keys")).scalar() == 1


@pytest.mark.parametrize("start, length, expected", [
    (at(9, 0), 30, True),     # first slot
    (at(8, 59), 30, False),   # one minute early
    (at(16, 30), 30, True),   # ends exactly at 17:00
    (at(16, 31), 30, False),  # would end at 17:01
    (at(16, 0), 60, True),
    (at(16, 15), 60, False),
])
def test_in_hours(dr_lee, start, length, expected):
    assert dr_lee.in_hours(start, length) is expected


def test_cancel_only_from_booked(db, kim, dr_lee):
    appointment = add_appointment(db, kim, dr_lee, at(10))
    appointment.cancel()
    assert appointment.status == "Cancelled"
    with pytest.raises(ValueError):
        appointment.cancel()
    with pytest.raises(ValueError):
        appointment.complete()  # Cancelled is final


def test_complete_only_from_booked(db, kim, dr_lee):
    appointment = add_appointment(db, kim, dr_lee, at(10))
    appointment.complete()
    assert appointment.status == "Completed"
    with pytest.raises(ValueError):
        appointment.cancel()  # Completed is final


def test_find_overlap_partial_and_back_to_back(db, kim, dr_lee):
    existing = add_appointment(db, kim, dr_lee, at(10), length=30)
    assert dr_lee.appointments == [existing]
    assert Appointment.find_overlap(dr_lee, at(10, 29), 30) == existing
    assert Appointment.find_overlap(dr_lee, at(9, 31), 30) == existing
    assert Appointment.find_overlap(dr_lee, at(9, 30), 30) is None
    assert Appointment.find_overlap(dr_lee, at(10, 30), 30) is None


def test_find_overlap_sees_a_long_visit_that_started_earlier(db, kim,
                                                             dr_lee):
    existing = add_appointment(db, kim, dr_lee, at(9), length=60)
    assert Appointment.find_overlap(dr_lee, at(9, 59), 30) == existing


def test_find_overlap_ignores_cancelled_and_other_doctors(db, kim, dr_lee,
                                                          dr_han):
    add_appointment(db, kim, dr_lee, at(11), status="Cancelled")
    assert Appointment.find_overlap(dr_lee, at(11), 30) is None
    add_appointment(db, kim, dr_han, at(12))
    assert Appointment.find_overlap(dr_lee, at(12), 30) is None


def test_find_patient_overlap_across_doctors(db, kim, park, dr_lee,
                                             dr_han):
    existing = add_appointment(db, kim, dr_lee, at(14))
    assert Appointment.find_patient_overlap(kim, at(14, 15), 30) == existing
    assert Appointment.find_patient_overlap(park, at(14), 30) is None


# --- US-06: book an appointment (FR-09 to FR-11), written test-first ----
#
# These tests go through the booking page as a Receptionist, so they stay
# the same when the rules move from the route into AppointmentService
# (Refactoring 1, Section 8.1). "Now" is fixed at Thursday 10 Dec 2026,
# 08:00 KST: tomorrow is a Friday, and 60 and 61 days ahead are both
# weekdays, so each date rule can be tested on its own.

NOW = datetime(2026, 12, 10, 8, 0)  # a Thursday


def tomorrow_at(hour, minute=0):
    return (NOW + timedelta(days=1)).replace(hour=hour, minute=minute)


@pytest.fixture
def fixed_now(monkeypatch):
    monkeypatch.setattr(clock, "now_kst", lambda: NOW)
    return NOW


@pytest.fixture
def desk(fixed_now, sign_in):
    """The test client, logged in as a Receptionist."""
    return sign_in("Receptionist")


def book(client, patient, doctor, start, length=30):
    """Post the booking form, as the Receptionist does."""
    return client.post("/appointments/new", data={
        "patient": patient.patient_number,
        "doctor": doctor.id,
        "date": start.date().isoformat(),
        "time": start.strftime("%H:%M"),
        "length": length,
    })


def booked(doctor=None, patient=None):
    """The Booked appointments in the database, oldest first."""
    query = Appointment.query.filter_by(status="Booked")
    if doctor is not None:
        query = query.filter_by(doctor_id=doctor.id)
    if patient is not None:
        query = query.filter_by(patient_id=patient.id)
    return query.order_by(Appointment.start).all()


def test_rejects_same_start_same_doctor(desk, db, dr_lee, kim, park):
    """1. A second 10:00 booking with Dr. Lee is rejected (FR-10)."""
    assert book(desk, kim, dr_lee, tomorrow_at(10)).status_code == 302
    response = book(desk, park, dr_lee, tomorrow_at(10))
    assert "Doctor already booked" in response.get_data(as_text=True)
    assert [a.patient for a in booked(dr_lee)] == [kim]


@pytest.mark.parametrize("hour, minute", [(9, 31), (10, 29)])
def test_rejects_partial_overlap(desk, db, dr_lee, kim, park, hour, minute):
    """2. Kim has Dr. Lee 10:00-10:30; Park at 09:31 or 10:29 shares at
    least one minute with Kim, so it is rejected (FR-10)."""
    book(desk, kim, dr_lee, tomorrow_at(10))
    response = book(desk, park, dr_lee, tomorrow_at(hour, minute))
    assert "Doctor already booked" in response.get_data(as_text=True)
    assert [a.patient for a in booked(dr_lee)] == [kim]


def test_accepts_back_to_back(desk, db, dr_lee, kim, park):
    """3. Kim has Dr. Lee 10:00-10:30; Park right before (09:30) and right
    after (10:30) shares no minute with Kim, so both are accepted
    (FR-10)."""
    book(desk, kim, dr_lee, tomorrow_at(10))
    assert book(desk, park, dr_lee, tomorrow_at(9, 30)).status_code == 302
    assert book(desk, park, dr_lee, tomorrow_at(10, 30)).status_code == 302
    assert [(a.patient, a.start) for a in booked(dr_lee)] == [
        (park, tomorrow_at(9, 30)), (kim, tomorrow_at(10)),
        (park, tomorrow_at(10, 30))]


def test_accepts_other_doctor_same_time(desk, db, dr_lee, dr_han, kim,
                                        park):
    """4. Kim has Dr. Lee at 10:00; Park with Dr. Han at 10:00 is
    accepted, because only the same doctor's visits clash (FR-10)."""
    book(desk, kim, dr_lee, tomorrow_at(10))
    assert book(desk, park, dr_han, tomorrow_at(10)).status_code == 302
    assert [a.patient for a in booked(dr_han)] == [park]


@pytest.fixture
def file_app(tmp_path, fixed_now):
    """An app on a temporary database FILE (decision 9): two connections
    to one :memory: database are not possible, so the lock can only be
    tested with a real file."""
    class FileConfig(TestConfig):
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{tmp_path / 'booking.db'}"

    app = create_app(FileConfig)
    yield app
    with app.app_context():
        _db.engine.dispose()


def test_concurrent_overlapping_bookings(file_app):
    """5. Two receptionists submit overlapping bookings with Dr. Lee at
    the same moment; exactly one is accepted (FR-10, Section 5.2)."""
    with file_app.app_context():
        lee = add_doctor(_db, "Lee Jun-ho")
        kim = add_patient(_db, "Kim Min-jun", date(1990, 3, 14),
                          "010-1234-5678")
        park = add_patient(_db, "Park Seo-yeon", date(1985, 7, 2),
                           "010-2222-3333")
        for username in ("desk.one", "desk.two"):
            add_user(_db, username, "Test Receptionist", "Receptionist",
                     password="Fake-pass-99", must_change_password=False)
        _db.session.commit()
        forms = [{"patient": p.patient_number, "doctor": lee.id,
                  "date": tomorrow_at(10).date().isoformat(),
                  "time": t, "length": 30}
                 for p, t in ((kim, "10:00"), (park, "10:15"))]

    clients = []
    for username in ("desk.one", "desk.two"):
        client = file_app.test_client()
        client.post("/login", data={"username": username,
                                    "password": "Fake-pass-99"})
        clients.append(client)

    together = threading.Barrier(2)
    status_codes = [None, None]

    def submit(i):
        together.wait()  # both posts leave at the same moment
        response = clients[i].post("/appointments/new", data=forms[i])
        status_codes[i] = response.status_code

    # Each thread gets an empty context, so it gets its own app context
    # and its own database session, like two requests on the server.
    threads = [threading.Thread(target=contextvars.Context().run,
                                args=(submit, i)) for i in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    with file_app.app_context():
        assert len(booked()) == 1
    assert sorted(status_codes) == [200, 302]  # one refused, one saved


def test_rejects_patient_overlap_two_doctors(desk, db, dr_lee, dr_han,
                                             kim):
    """6. Kim has Dr. Han 10:00-10:30; Kim with Dr. Lee at 10:15 is
    rejected, because one patient can't be in two rooms (FR-10b)."""
    book(desk, kim, dr_han, tomorrow_at(10))
    response = book(desk, kim, dr_lee, tomorrow_at(10, 15))
    assert "Patient already booked" in response.get_data(as_text=True)
    assert [a.doctor for a in booked(patient=kim)] == [dr_han]


@pytest.mark.parametrize("day, reason", [
    (date(2026, 12, 12), "Closed on Saturday and Sunday"),  # Saturday
    (date(2026, 12, 13), "Closed on Saturday and Sunday"),  # Sunday
    (NOW.date() + timedelta(days=61), "More than 60 days ahead"),  # Tue
])
def test_rejects_weekend_and_beyond_60_days(desk, db, dr_lee, kim, day,
                                            reason):
    """7. A Saturday, a Sunday and a start 61 calendar days ahead are
    rejected with the reason; the next Monday and exactly 60 days ahead
    are accepted (FR-11, decision 2)."""
    start = datetime.combine(day, tomorrow_at(10).time())
    response = book(desk, kim, dr_lee, start)
    assert reason in response.get_data(as_text=True)
    assert booked() == []
    for ok_day in (date(2026, 12, 14), NOW.date() + timedelta(days=60)):
        ok_start = datetime.combine(ok_day, tomorrow_at(10).time())
        assert book(desk, kim, dr_lee, ok_start).status_code == 302
    assert [a.start.date() for a in booked()] == [
        date(2026, 12, 14), date(2027, 2, 8)]


# --- the other FR-11 rules: past times and working hours ----------------

def test_rejects_past_and_earlier_today(sign_in, db, dr_lee, kim,
                                        monkeypatch):
    """A start yesterday or one minute ago today is rejected; one minute
    from now is accepted (FR-11, Figure 7.3)."""
    afternoon = NOW.replace(hour=14)
    # Set the clock before logging in, or the idle logout would end the
    # session.
    monkeypatch.setattr(clock, "now_kst", lambda: afternoon)
    desk = sign_in("Receptionist")
    for start in (afternoon - timedelta(days=1),
                  afternoon - timedelta(minutes=1)):
        response = book(desk, kim, dr_lee, start)
        assert "Time is in the past" in response.get_data(as_text=True)
    assert booked() == []
    soon = afternoon + timedelta(minutes=1)
    assert book(desk, kim, dr_lee, soon).status_code == 302
    assert [a.start for a in booked()] == [soon]


@pytest.mark.parametrize("hour, minute, length, accepted", [
    (8, 59, 30, False),   # one minute before Dr. Lee starts
    (9, 0, 30, True),     # first minute of the day
    (16, 30, 30, True),   # ends exactly at 17:00
    (16, 31, 30, False),  # would end at 17:01
    (16, 0, 60, True),
    (16, 15, 45, True),
    (16, 16, 45, False),
    (16, 15, 60, False),  # a long visit must end by 17:00 too
])
def test_rejects_outside_working_hours(desk, db, dr_lee, kim, hour, minute,
                                       length, accepted):
    """The whole visit must lie inside Dr. Lee's 09:00-17:00 (FR-11)."""
    response = book(desk, kim, dr_lee, tomorrow_at(hour, minute), length)
    if accepted:
        assert response.status_code == 302
        assert [(a.start, a.length) for a in booked()] == [
            (tomorrow_at(hour, minute), length)]
    else:
        assert "Outside working hours" in response.get_data(as_text=True)
        assert "09:00–17:00" in response.get_data(as_text=True)
        assert booked() == []


# --- US-06: the other acceptance criteria and the role check ------------

def test_free_slot_is_saved_as_booked(desk, db, dr_lee, kim):
    """Given a free slot inside working hours, when the Receptionist books
    it, then the appointment is saved as Booked (US-06, FR-09)."""
    response = book(desk, kim, dr_lee, tomorrow_at(11, 15), length=45)
    # Then the day page of that date, with the new visit (decision 42).
    assert response.headers["Location"].endswith(
        "/appointments/?date=2026-12-11")
    page = desk.get(response.headers["Location"]).get_data(as_text=True)
    assert ("Booked: Kim Min-jun with Lee Jun-ho, Fri 11 Dec 2026, "
            "11:15–12:00.") in page
    [appointment] = booked()
    assert (appointment.patient, appointment.doctor, appointment.start,
            appointment.length, appointment.status) == (
        kim, dr_lee, tomorrow_at(11, 15), 45, "Booked")


def test_booking_page_lists_active_doctors_and_fills_patient(desk, db,
                                                             dr_lee, dr_han,
                                                             kim):
    """The doctor list is the booking list of US-02 (active doctors
    only), and the patient page's link fills in the patient number."""
    dr_han.user.active = False
    db.session.commit()
    page = desk.get(f"/appointments/new?patient={kim.patient_number}"
                    ).get_data(as_text=True)
    assert "Lee Jun-ho (Family medicine)" in page
    assert "Han Mi-rae" not in page
    assert f'value="{kim.patient_number}"' in page
    detail = desk.get(f"/patients/{kim.id}").get_data(as_text=True)
    assert f"/appointments/new?patient={kim.patient_number}" in detail


def test_booking_page_shows_the_day_timeline(desk, db, dr_lee, kim):
    """The booking page shows the timeline of the chosen day next to the
    form, so free times are visible before booking (DESIGN.md §5; UI
    review finding 1). ?date= picks the day and fills in the Date field;
    without it, today is shown."""
    add_appointment(db, kim, dr_lee, tomorrow_at(10))
    db.session.commit()
    day = tomorrow_at(10).date().isoformat()
    page = desk.get(f"/appointments/new?date={day}").get_data(as_text=True)
    assert "mc-timeline" in page
    assert "Fri 11 Dec 2026" in page
    assert kim.name in page
    date_input = re.search(r'<input[^>]*id="date"[^>]*>', page).group(0)
    assert f'value="{day}"' in date_input
    page = desk.get("/appointments/new").get_data(as_text=True)
    assert "Thu 10 Dec 2026 · Today" in page
    assert kim.name not in page


def test_booking_page_keeps_the_day_after_an_error(desk, db, dr_lee, kim,
                                                   park):
    """A refused booking shows the timeline of the date that was typed,
    with the visit that is in the way."""
    add_appointment(db, park, dr_lee, tomorrow_at(10))
    db.session.commit()
    page = book(desk, kim, dr_lee, tomorrow_at(10)).get_data(as_text=True)
    assert "Doctor already booked" in page
    assert "Fri 11 Dec 2026" in page
    assert park.name in page


def test_date_picker_offers_today_up_to_60_days(desk, db, dr_lee):
    """The Date field only offers the days the service accepts: today up
    to 60 calendar days ahead (FR-11, decision 2; UI review finding 12).
    The time field keeps any minute: there is no fixed-slot rule."""
    page = desk.get("/appointments/new").get_data(as_text=True)
    date_input = re.search(r'<input[^>]*id="date"[^>]*>', page).group(0)
    assert 'min="2026-12-10"' in date_input
    assert 'max="2027-02-08"' in date_input
    time_input = re.search(r'<input[^>]*id="time"[^>]*>', page).group(0)
    assert "step=" not in time_input


def test_patient_help_text_is_linked(desk, db, dr_lee):
    """The help under Patient number is read with the field, and an error
    is added to it (UI review finding 13)."""
    page = desk.get("/appointments/new").get_data(as_text=True)
    assert 'id="patient-help"' in page
    assert 'aria-describedby="patient-help"' in page
    page = desk.post("/appointments/new", data={"patient": ""}
                     ).get_data(as_text=True)
    assert 'aria-describedby="patient-help patient-error"' in page


def test_doctor_must_be_chosen(desk, db, dr_lee, kim):
    """The doctor list starts at "Choose a doctor", so no doctor is picked
    by accident; booking without one is refused (UI review finding 2)."""
    page = desk.get("/appointments/new").get_data(as_text=True)
    assert '<option selected value="">Choose a doctor</option>' in page
    response = desk.post("/appointments/new", data={
        "patient": kim.patient_number, "doctor": "",
        "date": "2026-12-11", "time": "10:00", "length": 30})
    assert ("Doctor: choose a doctor from the list."
            in response.get_data(as_text=True))
    assert booked() == []


def test_doctor_error_is_linked_to_the_list(desk, db, dr_lee, kim):
    """The doctor error is tied to the doctor list for screen readers,
    like every other field error (UI review finding 6)."""
    page = desk.post("/appointments/new", data={
        "patient": kim.patient_number, "doctor": "",
        "date": "2026-12-11", "time": "10:00", "length": 30,
    }).get_data(as_text=True)
    assert 'id="doctor-error"' in page
    assert 'aria-describedby="doctor-error"' in page
    assert 'aria-invalid="true"' in page


def test_rejects_unknown_patient_other_length_and_inactive_doctor(
        desk, db, dr_lee, dr_han, kim):
    response = desk.post("/appointments/new", data={
        "patient": "P09999", "doctor": dr_lee.id,
        "date": "2026-12-11", "time": "10:00", "length": 30})
    assert ("Patient number: no patient has this number."
            in response.get_data(as_text=True))
    # Only 30, 45 or 60 minutes (A2), and only doctors on the list.
    assert book(desk, kim, dr_lee, tomorrow_at(10), 20).status_code == 200
    dr_han.user.active = False
    db.session.commit()
    response = book(desk, kim, dr_han, tomorrow_at(10))
    assert ("Doctor: choose a doctor from the list."
            in response.get_data(as_text=True))
    assert booked() == []


def test_patient_number_may_be_typed_in_small_letters(desk, db, dr_lee,
                                                      kim):
    response = desk.post("/appointments/new", data={
        "patient": " p00001 ", "doctor": dr_lee.id,
        "date": "2026-12-11", "time": "10:00", "length": 30})
    assert response.status_code == 302
    assert [a.patient for a in booked()] == [kim]


@pytest.mark.parametrize("role", ["Admin", "Doctor", "Patient"])
@pytest.mark.parametrize("method", ["get", "post"])
def test_booking_returns_403_for_other_roles(fixed_now, sign_in, db, dr_lee,
                                             kim, role, method):
    """Only the Receptionist books (Section 3.2, FR-02)."""
    client = sign_in(role)
    response = getattr(client, method)("/appointments/new", data={
        "patient": kim.patient_number, "doctor": dr_lee.id,
        "date": "2026-12-11", "time": "10:00", "length": 30})
    assert response.status_code == 403
    assert booked() == []


def test_booking_takes_at_most_2_seconds_with_5000_patients(desk, db,
                                                            dr_lee):
    """NFR-06: one timed booking with the 5,000-patient seed."""
    seed_patients(db, count=5000)
    db.session.commit()
    patient = Patient.query.order_by(Patient.id.desc()).first()  # last
    started = time.perf_counter()
    response = book(desk, patient, dr_lee, tomorrow_at(10))
    elapsed = time.perf_counter() - started
    assert response.status_code == 302
    assert elapsed <= 2.0, f"booking took {elapsed:.2f} s"


# --- US-07: cancel an appointment (FR-12) -------------------------------

def cancel(client, appointment):
    return client.post(f"/appointments/{appointment.id}/cancel")


def test_cancel_booked_appointment(desk, db, dr_lee, kim):
    """Given a Booked appointment, when the Receptionist cancels it, then
    its status is Cancelled (US-07, FR-12)."""
    appointment = add_appointment(db, kim, dr_lee, tomorrow_at(10))
    db.session.commit()
    confirm = desk.get(f"/appointments/{appointment.id}/cancel")
    assert "Cancel appointment?" in confirm.get_data(as_text=True)
    assert appointment.status == "Booked"  # asking changes nothing
    response = cancel(desk, appointment)
    assert response.headers["Location"].endswith(
        "/appointments/?date=2026-12-11")
    page = desk.get(response.headers["Location"]).get_data(as_text=True)
    assert ("Cancelled: Kim Min-jun with Lee Jun-ho, Fri 11 Dec 2026, "
            "10:00–10:30. The time is free again.") in page
    assert db.session.get(Appointment, appointment.id).status == "Cancelled"


def test_cancel_past_no_show(desk, db, dr_lee, kim):
    """Given a Booked appointment whose start is in the past (the patient
    did not come), when the Receptionist cancels it, then its status is
    Cancelled (US-07, FR-12)."""
    yesterday = NOW.replace(hour=10) - timedelta(days=1)
    appointment = add_appointment(db, kim, dr_lee, yesterday)
    db.session.commit()
    assert cancel(desk, appointment).status_code == 302
    assert db.session.get(Appointment, appointment.id).status == "Cancelled"


def test_cancelled_slot_can_be_booked_again(desk, db, dr_lee, kim, park):
    """Given that appointment is Cancelled, when another patient is booked
    in the same slot, then the booking is accepted (US-07, FR-12)."""
    book(desk, kim, dr_lee, tomorrow_at(10))
    [kims] = booked()
    cancel(desk, kims)
    assert book(desk, park, dr_lee, tomorrow_at(10)).status_code == 302
    assert [a.patient for a in booked(dr_lee)] == [park]


@pytest.mark.parametrize("status", ["Completed", "Cancelled"])
def test_cancel_refused_unless_booked(desk, db, dr_lee, kim, status):
    """Completed and Cancelled are final (Figure 4.5, A6)."""
    appointment = add_appointment(db, kim, dr_lee, tomorrow_at(10),
                                  status=status)
    db.session.commit()
    for method in ("get", "post"):
        response = getattr(desk, method)(
            f"/appointments/{appointment.id}/cancel")
        assert response.status_code == 302
        page = desk.get(response.headers["Location"]).get_data(
            as_text=True)
        assert f"This appointment is {status} and can&#39;t be" in page
    assert db.session.get(Appointment, appointment.id).status == status


def test_cancel_unknown_appointment_is_404(desk, db):
    assert desk.post("/appointments/999/cancel").status_code == 404


def test_day_page_shows_that_day_only(desk, db, dr_lee, dr_han, kim, park):
    """The day page: the timeline has a column per doctor and the
    table lists that day's visits, with Cancel only on Booked ones."""
    booked_one = add_appointment(db, kim, dr_lee, tomorrow_at(10), 45)
    done = add_appointment(db, park, dr_han, tomorrow_at(11),
                           status="Completed")
    add_appointment(db, park, dr_lee, tomorrow_at(10) + timedelta(days=1))
    db.session.commit()
    page = desk.get("/appointments/?date=2026-12-11").get_data(as_text=True)
    assert "Fri 11 Dec 2026" in page
    assert page.count('class="mc-tl-col"') == 2  # Han and Lee
    assert "10:00–10:45" in page and "11:00–11:30" in page
    # Timeline block, table row and the "Create bill" link's label (US-10).
    assert page.count("Park Seo-yeon") == 3
    assert f"/bills/new/{done.id}" in page
    assert f"/appointments/{booked_one.id}/cancel" in page
    assert f"/appointments/{done.id}/cancel" not in page
    assert "/appointments/?date=2026-12-10" in page  # previous day
    assert "/appointments/?date=2026-12-12" in page  # next day


def test_day_page_timeline_geometry(desk, db, dr_lee, dr_han, kim):
    """Hours run from the earliest start (Lee 09:00) to the latest end
    (Han 18:00), 96 px an hour; a block's height is its length; a
    cancelled visit is only in the table (decision 47)."""
    add_appointment(db, kim, dr_lee, tomorrow_at(10, 30), 45)
    add_appointment(db, kim, dr_lee, tomorrow_at(14), status="Cancelled")
    db.session.commit()
    page = desk.get("/appointments/?date=2026-12-11").get_data(as_text=True)
    assert "--mc-tl-height: 864px" in page  # 9 hours x 96 px
    assert "top: 144px; height: 72px" in page  # 10:30, 45 min
    assert page.count('class="mc-tl-block') == 1
    assert "Cancelled</span>" in page  # still in the table


def test_day_page_opens_on_today_with_now_line(sign_in, db, dr_lee,
                                               monkeypatch):
    # Clock first, then log in (or the idle logout ends the session).
    monkeypatch.setattr(clock, "now_kst", lambda: NOW.replace(hour=13))
    desk = sign_in("Receptionist")
    for path in ("/appointments/", "/appointments/?date=not-a-date"):
        page = desk.get(path).get_data(as_text=True)
        assert "Thu 10 Dec 2026" in page and "Today" in page
        assert 'class="mc-tl-now" style="top: 384px"' in page  # 13:00


def test_empty_day_says_so_above_the_timeline(desk, db, dr_lee):
    """An empty day is told first, not below an empty timeline (UI review
    finding 8)."""
    page = desk.get("/appointments/?date=2026-12-11").get_data(as_text=True)
    assert (page.index("No appointments on this day.")
            < page.index('class="mc-timeline"'))


def test_timeline_blocks_name_their_status(desk, db, dr_lee, kim, park):
    """Each block says its status in words, so colour is never the only
    signal (DESIGN.md §7; UI review finding 9)."""
    add_appointment(db, kim, dr_lee, tomorrow_at(10))
    add_appointment(db, park, dr_lee, tomorrow_at(11), status="Completed")
    db.session.commit()
    page = desk.get("/appointments/?date=2026-12-11").get_data(as_text=True)
    assert '<span class="mc-tl-status">· Booked</span>' in page
    assert '<span class="mc-tl-status">· Completed</span>' in page
    assert "No appointments on this day." not in page


def test_day_page_without_doctors_or_visits(desk, db):
    page = desk.get("/appointments/?date=2026-12-11").get_data(as_text=True)
    assert "No appointments on this day." in page
    assert "mc-timeline" not in page


@pytest.mark.parametrize("role", ["Admin", "Doctor", "Patient"])
def test_day_and_cancel_return_403_for_other_roles(fixed_now, sign_in, db,
                                                   dr_lee, kim, role):
    """Only the Receptionist cancels (Section 3.2, FR-02)."""
    appointment = add_appointment(db, kim, dr_lee, tomorrow_at(10))
    db.session.commit()
    client = sign_in(role)
    assert client.get("/appointments/").status_code == 403
    path = f"/appointments/{appointment.id}/cancel"
    assert client.get(path).status_code == 403
    assert client.post(path).status_code == 403
    assert db.session.get(Appointment, appointment.id).status == "Booked"


def test_cancel_needs_csrf_token(app, desk, db, dr_lee, kim):
    """The cancel form carries a token; a POST without one is refused."""
    appointment = add_appointment(db, kim, dr_lee, tomorrow_at(10))
    db.session.commit()
    app.config["WTF_CSRF_ENABLED"] = True
    page = desk.get(f"/appointments/{appointment.id}/cancel")
    assert 'name="csrf_token"' in page.get_data(as_text=True)
    assert cancel(desk, appointment).status_code == 400
    assert db.session.get(Appointment, appointment.id).status == "Booked"


# --- AppointmentService.check_date() (component test, decision 43) -----

@pytest.mark.parametrize("start, reason", [
    (datetime(2026, 12, 12, 10, 0), "Closed on Saturday and Sunday"),
    (datetime(2026, 12, 13, 10, 0), "Closed on Saturday and Sunday"),
    (NOW + timedelta(days=61, hours=2), "More than 60 days ahead"),
    (NOW - timedelta(minutes=1), "Time is in the past"),  # earlier today
])
def test_check_date_rejects(db, fixed_now, start, reason):
    """check_date(t) rejects a Saturday, a Sunday, a start 61 days ahead
    and a time one minute ago (FR-11, Section 7.1 test 7)."""
    with pytest.raises(BookingError, match=reason):
        AppointmentService(db).check_date(start)


@pytest.mark.parametrize("start", [
    datetime(2026, 12, 14, 10, 0),       # the next Monday
    NOW + timedelta(days=60, hours=2),   # exactly 60 days ahead (Mon)
    NOW,                                 # now itself is not the past
])
def test_check_date_accepts(db, fixed_now, start):
    assert AppointmentService(db).check_date(start) is None


def test_day_page_has_a_date_picker(desk, db):
    """US-07: besides Previous day and Next day, the Receptionist can jump
    to any date with a calendar picker; it shows the day on screen, and a
    Today button leads back when another day is shown."""
    page = desk.get("/appointments/?date=2026-12-24").get_data(as_text=True)
    assert 'type="date"' in page
    assert 'name="date"' in page and 'value="2026-12-24"' in page
    assert ">Go</button>" in page
    assert ">Today</a>" in page
    today = desk.get("/appointments/").get_data(as_text=True)
    assert ">Today</a>" not in today
