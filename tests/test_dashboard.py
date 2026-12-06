"""US-12 admin dashboard (FR-20).

"Now" is fixed at Thursday 10 Dec 2026, 08:00 KST."""
from datetime import date, datetime

import pytest

from seed_fake_data import add_appointment, add_bill
from services import clock
from services.billing import BillingService
from services.booking import AppointmentService

NOW = datetime(2026, 12, 10, 8, 0)


@pytest.fixture
def admin(monkeypatch, sign_in):
    # Clock first, then log in (or the idle logout ends the session).
    monkeypatch.setattr(clock, "now_kst", lambda: NOW)
    return sign_in("Admin")


def at(hour, minute=0, day=10):
    return datetime(2026, 12, day, hour, minute)


@pytest.fixture
def clinic(db, kim, park, dr_lee, dr_han):
    """3 Booked appointments today and 2 Unpaid bills (US-12 criterion),
    plus records that must not be counted."""
    add_appointment(db, kim, dr_lee, at(9))
    add_appointment(db, park, dr_lee, at(10))
    add_appointment(db, kim, dr_han, at(14, 30), length=45)
    add_appointment(db, park, dr_han, at(11), status="Cancelled")
    add_appointment(db, kim, dr_lee, at(9, day=11))  # tomorrow
    for day, patient, amount in ((7, kim, 45000), (8, park, 38500)):
        visit = add_appointment(db, patient, dr_lee, at(10, day=day),
                                status="Completed")
        add_bill(db, visit, amount)
    paid = add_appointment(db, kim, dr_han, at(11, day=8),
                           status="Completed")
    add_bill(db, paid, 12000, status="Paid", paid_date=date(2026, 12, 8))
    db.session.commit()


def stat(page, name):
    start = page.index(f'id="stat-{name}">') + len(f'id="stat-{name}">')
    return page[start:page.index("</p>", start)]


def test_dashboard_shows_3_appointments_and_2_unpaid(admin, clinic):
    """Given 3 Booked appointments today and 2 Unpaid bills, when the
    Admin opens the dashboard, then it shows 3 appointments and
    "2 unpaid" (US-12, FR-20)."""
    response = admin.get("/dashboard/")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert stat(page, "appointments") == "3"
    assert stat(page, "unpaid") == "2 unpaid"
    assert "Thu 10 Dec 2026" in page
    assert "09:00–09:30" in page and "14:30–15:15" in page
    assert "11:00" not in page  # Cancelled
    assert page.count(">Booked</span>") == 3


def test_completed_visits_today_count_too(admin, db, clinic, kim, dr_han):
    """Decision 62: all of today's appointments except Cancelled, so a
    visit already done still counts (unlike the doctor's list)."""
    add_appointment(db, kim, dr_han, at(8), status="Completed")
    db.session.commit()
    page = admin.get("/dashboard/").get_data(as_text=True)
    assert stat(page, "appointments") == "4"
    assert ">Completed</span>" in page


def test_dashboard_shows_no_patient_names(admin, clinic):
    """Decision 63: the Admin has no access to patient details."""
    page = admin.get("/dashboard/").get_data(as_text=True)
    for text in ("Kim Min-jun", "Park Seo-yeon", "P00001", "P00002"):
        assert text not in page
    assert "Lee Jun-ho" in page and "Han Mi-rae" in page


def test_empty_dashboard(admin, db):
    page = admin.get("/dashboard/").get_data(as_text=True)
    assert stat(page, "appointments") == "0"
    assert stat(page, "unpaid") == "0 unpaid"
    assert "No appointments today." in page


@pytest.mark.parametrize("role", ["Doctor", "Receptionist", "Patient"])
def test_dashboard_returns_403_for_other_roles(sign_in, db, role):
    """Given a Doctor is logged in, when the Doctor opens the dashboard,
    then HTTP 403 is returned (US-12, FR-02)."""
    response = sign_in(role).get("/dashboard/")
    assert response.status_code == 403
    assert b"Access denied" in response.data


def test_dashboard_without_login_goes_to_login(client, db):
    response = client.get("/dashboard/")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


# --- the two service reads (component tests) ----------------------------

def test_clinic_day_and_unpaid_count(db, clinic):
    day = AppointmentService(db).clinic_day(date(2026, 12, 10))
    assert [a.start.hour for a in day] == [9, 10, 14]
    assert BillingService(db).unpaid_count() == 2
