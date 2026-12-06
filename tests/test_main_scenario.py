"""Acceptance: the main scenario of Figure 3.1 / Section 7.2, end to end.

One system test that goes through the pages with the Flask test client,
as the Admin, the Receptionist, Dr. Lee and Kim would, and checks the
page and the database after every step. Each person uses their own test
client, like their own PC or the kiosk.

"Now" is fixed at Thursday 10 Dec 2026, 08:00 KST (a weekday), before
anyone logs in, so the idle logout never ends a session."""
import re
from datetime import date, datetime, time

import pytest

from models import Appointment, Bill, Consultation, Doctor, Patient, User
from seed_fake_data import add_user
from services import clock

NOW = datetime(2026, 12, 10, 8, 0)  # a Thursday
VISIT = datetime(2026, 12, 10, 10, 0)


@pytest.fixture
def fixed_now(monkeypatch):
    monkeypatch.setattr(clock, "now_kst", lambda: NOW)
    return NOW


def log_in(app, username, password):
    """A new test client (one person's browser), logged in."""
    browser = app.test_client()
    browser.post("/login", data={"username": username,
                                 "password": password})
    return browser


def secrets(page):
    """The values in the monospace boxes: username/patient number, then
    the temporary password."""
    return re.findall(r'class="mc-secret mc-mono">([^<]+)<', page)


def change_password(browser, temporary, new):
    """FR-21: every other page sends the user here first."""
    response = browser.post("/change-password", data={
        "current_password": temporary, "new_password": new,
        "confirm_password": new})
    assert response.status_code == 302


def text(response):
    assert response.status_code == 200
    return response.get_data(as_text=True)


def test_main_scenario_kim_min_jun(app, db, fixed_now):
    add_user(db, "admin.choi", "Choi Admin", "Admin",
             password="Admin-pass-99", must_change_password=False)
    add_user(db, "desk.yoon", "Yoon Desk", "Receptionist",
             password="Desk-pass-99", must_change_password=False)
    db.session.commit()
    admin = log_in(app, "admin.choi", "Admin-pass-99")
    desk = log_in(app, "desk.yoon", "Desk-pass-99")

    # 1. Admin adds Dr. Lee (09:00-17:00) with a login (FR-03).
    page = text(admin.post("/staff/doctors/new", data={
        "name": "Lee Jun-ho", "specialty": "Family medicine",
        "start_time": "09:00", "end_time": "17:00", "username": "dr.lee"}))
    assert "Lee Jun-ho is added" in page
    username, doctor_temp = secrets(page)
    assert username == "dr.lee"
    lee = Doctor.query.one()
    assert (lee.start_time, lee.end_time) == (time(9, 0), time(17, 0))
    assert lee.user.role == "Doctor" and lee.user.must_change_password
    assert lee.user.check_password(doctor_temp)

    # 2. Receptionist registers Kim Min-jun; she gets P0000x and a portal
    #    login with a temporary password (FR-05, FR-06).
    page = text(desk.post("/patients/new", data={
        "name": "Kim Min-jun", "birth_date": "1990-03-14",
        "phone": "010-1234-5678", "gender": "", "address": ""}))
    number, kim_temp = secrets(page)
    assert re.fullmatch(r"P0000\d", number)
    assert "Kim Min-jun is registered as" in page
    kim = Patient.query.one()
    assert kim.patient_number == number
    assert kim.birth_date == date(1990, 3, 14)
    assert kim.user.username == number and kim.user.role == "Patient"
    assert kim.user.must_change_password
    assert kim.user.check_password(kim_temp)

    # 3. Receptionist books Kim with Dr. Lee on a weekday at 10:00, 30 min;
    #    a second overlapping booking is refused (FR-09, FR-10).
    booking = {"patient": number, "doctor": lee.id, "date": "2026-12-10",
               "time": "10:00", "length": 30}
    response = desk.post("/appointments/new", data=booking)
    assert response.status_code == 302
    page = text(desk.get(response.headers["Location"]))
    assert "Booked: Kim Min-jun with Lee Jun-ho, Thu 10 Dec 2026, " \
           "10:00–10:30." in page
    page = text(desk.post("/appointments/new",
                          data=dict(booking, time="10:15")))
    assert "Doctor already booked" in page
    visit = Appointment.query.one()  # the refused one was not saved
    assert (visit.start, visit.length, visit.status) == (VISIT, 30,
                                                         "Booked")
    assert (visit.patient, visit.doctor) == (kim, lee)

    # 4. Dr. Lee logs in (forced password change, FR-21), sees Kim on
    #    today's list (FR-13), records diagnosis + a 5-day prescription;
    #    the appointment becomes Completed (FR-15).
    doctor = log_in(app, "dr.lee", doctor_temp)
    response = doctor.get("/consultations/today")
    assert response.headers["Location"].endswith("/change-password")
    change_password(doctor, doctor_temp, "Lee-own-pass-1")
    assert not lee.user.must_change_password
    page = text(doctor.get("/consultations/today"))
    assert "Thu 10 Dec 2026" in page and "1 appointment booked" in page
    assert "Kim Min-jun" in page and number in page and "10:00–10:30" in page
    response = doctor.post(f"/consultations/{visit.id}/record", data={
        "diagnosis": "Acute bronchitis", "notes": "Rest, fluids.",
        "medicine_1": "Amoxicillin 500 mg", "dose_1": "3 times a day",
        "days_1": "5"})
    assert response.status_code == 302
    page = text(doctor.get(response.headers["Location"]))
    assert "Visit recorded: Kim Min-jun" in page
    assert "No more appointments today." in page
    assert visit.status == "Completed"
    consultation = Consultation.query.one()
    assert consultation.appointment == visit
    assert consultation.diagnosis == "Acute bronchitis"
    [line] = consultation.prescriptions
    assert (line.medicine, line.dose, line.days) == (
        "Amoxicillin 500 mg", "3 times a day", 5)

    # 5. Receptionist creates a 45,000 KRW bill, marks it Paid (FR-16,
    #    FR-17).
    response = desk.post(f"/bills/new/{visit.id}",
                         data={"amount": "45,000"})
    assert response.status_code == 302
    page = text(desk.get(response.headers["Location"]))
    assert "Bill saved: 45,000 KRW, Unpaid." in page
    bill = Bill.query.one()
    assert (bill.appointment, bill.amount, bill.status) == (visit, 45000,
                                                            "Unpaid")
    response = desk.post(f"/bills/{bill.id}/pay")
    page = text(desk.get(response.headers["Location"]))
    assert "Paid: 45,000 KRW on Thu 10 Dec 2026." in page
    assert (bill.status, bill.paid_date) == ("Paid", date(2026, 12, 10))

    # 6. Kim logs in at the kiosk (password change first), sees her visit,
    #    current prescription, and the Paid bill, read-only (FR-18, FR-19).
    kiosk = log_in(app, number, kim_temp)
    response = kiosk.get("/portal/")
    assert response.headers["Location"].endswith("/change-password")
    change_password(kiosk, kim_temp, "Kim-own-pass-1")
    assert not kim.user.must_change_password
    page = text(kiosk.get("/portal/"))
    assert "Hello, Kim Min-jun" in page and number in page
    assert "Acute bronchitis" in page and "with Lee Jun-ho" in page
    assert "Amoxicillin 500 mg" in page and "Day 1 of 5" in page
    assert "45,000 KRW" in page and "paid Thu 10 Dec 2026" in page
    assert "mc-status-paid" in page
    assert "No appointments booked." in page
    assert page.count("<form") == 1 and 'id="logout-form"' in page
    assert kiosk.post("/portal/").status_code == 405
    assert kiosk.get(f"/bills/{bill.id}").status_code == 403

    # 7. Admin sees the dashboard with today's appointment and 0 unpaid
    #    bills (FR-20).
    page = text(admin.get("/dashboard/"))
    assert 'id="stat-appointments">1</p>' in page
    assert 'id="stat-unpaid">0 unpaid</p>' in page
    assert "10:00–10:30" in page and "Lee Jun-ho" in page
    assert "mc-status-completed" in page
    assert "Kim Min-jun" not in page  # no patient names (decision 63)
    assert User.query.count() == 4  # admin, desk, Dr. Lee, Kim
