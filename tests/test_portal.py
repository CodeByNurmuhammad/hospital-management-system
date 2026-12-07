"""US-11 patient portal (FR-18, FR-19, NFR-06).

"Now" is fixed at Thursday 10 Dec 2026, 09:00 KST. Kim had a visit with
Dr. Lee on Monday 7 Dec (5 days of medicine: day 4 of 5 today) and has
two more visits booked. Park has records of her own, which Kim must
never see."""
import time
from datetime import datetime

import pytest

from models import Appointment, Bill, Consultation
from seed_fake_data import (add_appointment, add_bill, add_consultation,
                            seed_patients)
from services import clock

NOW = datetime(2026, 12, 10, 9, 0)
PASSWORD = "Kim-own-pass-1"


@pytest.fixture
def records(db, kim, park, dr_lee, dr_han):
    """Kim's and Park's records, as the clinic would have them."""
    visit = add_appointment(db, kim, dr_lee, datetime(2026, 12, 7, 10, 0),
                            status="Completed")
    add_consultation(db, visit, "Acute bronchitis", notes="Rest, fluids.",
                     prescriptions=[("Amoxicillin 500 mg", "3 times a day",
                                     5),
                                    ("Cough syrup", "10 ml at night", 2)])
    add_bill(db, visit, 45000)
    old = add_appointment(db, kim, dr_han, datetime(2026, 11, 2, 11, 0),
                          status="Completed")
    add_consultation(db, old, "Seasonal allergy",
                     prescriptions=[("Cetirizine 10 mg", "once a day", 7)])
    add_bill(db, old, 12000, status="Paid",
             paid_date=datetime(2026, 11, 2).date())
    add_appointment(db, kim, dr_lee, datetime(2026, 12, 14, 9, 30))
    add_appointment(db, kim, dr_han, datetime(2026, 12, 21, 14, 0))
    add_appointment(db, kim, dr_lee, datetime(2026, 12, 11, 9, 0),
                    status="Cancelled")
    add_appointment(db, kim, dr_lee, datetime(2026, 12, 9, 9, 0))  # past
    # Park's records.
    hers = add_appointment(db, park, dr_han, datetime(2026, 12, 8, 10, 0),
                           status="Completed")
    add_consultation(db, hers, "Migraine",
                     prescriptions=[("Sumatriptan 50 mg", "when needed",
                                     10)])
    add_bill(db, hers, 38500)
    add_appointment(db, park, dr_lee, datetime(2026, 12, 15, 10, 0))
    db.session.commit()
    return kim


@pytest.fixture
def as_kim(client, db, kim, monkeypatch):
    """Kim logged in at the kiosk. The clock is set before logging in."""
    monkeypatch.setattr(clock, "now_kst", lambda: NOW)
    kim.user.set_password(PASSWORD)
    db.session.commit()
    client.post("/login", data={"username": "P00001",
                                "password": PASSWORD})
    return client


def portal(client):
    response = client.get("/portal/")
    assert response.status_code == 200
    return response.get_data(as_text=True)


def test_kim_sees_her_records_read_only(records, as_kim):
    """Given Kim is logged in, when Kim opens the portal, then Kim's
    consultations, current prescriptions, upcoming appointments and bills
    are shown read-only (US-11, FR-18)."""
    page = portal(as_kim)
    assert "Hello, Kim Min-jun" in page and "P00001" in page
    # Upcoming: the next one in the navy band, the later one listed.
    assert "Next appointment" in page
    assert "Mon 14 Dec 2026, 09:30–10:00" in page
    assert "Need a different time? Please speak to reception." in page
    assert "Mon 21 Dec 2026, 14:00" in page
    assert "Fri 11 Dec 2026" not in page  # Cancelled
    assert "Wed 9 Dec 2026" not in page  # in the past
    # Current medicines: day 1 is the visit day (decision 3).
    assert "Amoxicillin 500 mg" in page and "Day 4 of 5" in page
    assert "Cough syrup, 10 ml at night, 2 days" in page  # past visits
    assert "Day 4 of 2" not in page  # finished on 8 Dec, not current
    # Bills with their status pills.
    assert "45,000 KRW" in page and ">Unpaid</span>" in page
    assert "12,000 KRW" in page and ">Paid</span>" in page
    # Past visits, newest first.
    assert page.index("Acute bronchitis") < page.index("Seasonal allergy")
    # Read-only: no forms except Logout, no buttons that change data.
    assert page.count("<form") == 1 and 'id="logout-form"' in page
    assert "This page is read-only." in page


def test_kim_sees_nothing_of_park(records, as_kim):
    page = portal(as_kim)
    for text in ("Park Seo-yeon", "P00002", "Migraine", "Sumatriptan",
                 "38,500", "Tue 15 Dec 2026"):
        assert text not in page


def test_current_medicine_ends_on_its_last_day(records, client, db,
                                               monkeypatch):
    """5 days from Mon 7 Dec: Fri 11 Dec is day 5, Sat 12 Dec is over."""
    monkeypatch.setattr(clock, "now_kst", lambda: datetime(2026, 12, 11, 9))
    records.user.set_password(PASSWORD)
    db.session.commit()
    client.post("/login", data={"username": "P00001",
                                "password": PASSWORD})
    assert "Day 5 of 5" in portal(client)
    monkeypatch.setattr(clock, "now_kst", lambda: datetime(2026, 12, 12, 9))
    client.post("/logout")
    client.post("/login", data={"username": "P00001",
                                "password": PASSWORD})
    page = portal(client)
    assert "Amoxicillin 500 mg, 3 times a day, 5 days" in page  # history
    assert "Day " not in page
    assert "No medicines to take right now." in page


def test_empty_portal(db, as_kim):
    page = portal(as_kim)
    assert "No appointments booked." in page
    assert "No medicines to take right now." in page
    assert "No bills." in page and "No visits recorded yet." in page


def test_greeting_has_no_empty_photo_panel(db, as_kim):
    """Until a photo is chosen the greeting stands alone: no empty navy
    panel next to it (decision 61; UI review finding 4)."""
    page = portal(as_kim)
    assert "Hello, Kim Min-jun" in page
    assert "mc-portal-hero-panel" not in page


def test_patient_login_without_patient_details(sign_in, db):
    page = portal(sign_in("Patient"))
    assert "Hello, Test Patient" in page and "No bills." in page


STAFF_PAGES = ["/patients/", "/patients/new", "/patients/{park}",
               "/patients/{park}/edit",
               "/consultations/patients/{park}/history",
               "/consultations/today", "/consultations/{visit}/record",
               "/appointments/", "/appointments/new",
               "/appointments/{visit}/cancel", "/bills/{bill}",
               "/bills/new/{visit}", "/staff/", "/staff/doctors",
               "/staff/accounts", "/dashboard/"]


def ids(db, park):
    visit = Appointment.query.filter_by(patient_id=park.id,
                                        status="Completed").one()
    bill = Bill.query.filter_by(appointment_id=visit.id).one()
    return {"park": park.id, "visit": visit.id, "bill": bill.id}


def test_kim_asking_for_another_patients_record_gets_403(records, park,
                                                         as_kim, db):
    """Given Kim is logged in, when Kim requests another patient's record,
    then HTTP 403 is returned (US-11, FR-19)."""
    found = ids(db, park)
    for path in STAFF_PAGES:
        response = as_kim.get(path.format(**found))
        assert response.status_code == 403, path
        assert "Migraine" not in response.get_data(as_text=True)


def test_portal_ignores_an_id_in_the_url(records, park, as_kim):
    """The portal takes the patient from the session only."""
    for path in (f"/portal/?patient={park.id}",
                 f"/portal/?patient_id={park.id}&id={park.id}"):
        page = as_kim.get(path).get_data(as_text=True)
        assert "Kim Min-jun" in page and "Migraine" not in page
    assert as_kim.get(f"/portal/{park.id}").status_code == 404


def test_kim_cannot_change_anything(records, park, as_kim, db):
    """Every change is refused: 403 on staff actions, 405 on the portal
    (FR-19). Nothing in the database changes."""
    found = ids(db, park)
    mine = Appointment.query.filter_by(patient_id=records.id,
                                       status="Booked").first()
    my_bill = Bill.query.filter_by(status="Unpaid").join(Appointment).filter(
        Appointment.patient_id == records.id).one()
    posts = {"/appointments/new": {"patient": "P00001", "doctor": "1",
                                   "date": "2026-12-16", "time": "10:00",
                                   "length": "30"},
             f"/appointments/{mine.id}/cancel": {},
             f"/appointments/{found['visit']}/cancel": {},
             f"/consultations/{mine.id}/record": {"diagnosis": "x"},
             f"/bills/{my_bill.id}/pay": {},
             f"/bills/{my_bill.id}/amount": {"amount": "1"},
             f"/bills/{found['bill']}/pay": {},
             "/patients/new": {"name": "X", "birth_date": "2000-01-01",
                               "phone": "010-0000-0000"},
             f"/patients/{found['park']}/edit": {"phone": "010-0000-0000"},
             "/staff/accounts/1/deactivate": {}}
    for path, data in posts.items():
        assert as_kim.post(path, data=data).status_code == 403, path
    for method in ("post", "put", "patch", "delete"):
        assert getattr(as_kim, method)("/portal/").status_code == 405
    db.session.expire_all()
    assert mine.status == "Booked"
    assert (my_bill.status, my_bill.amount) == ("Unpaid", 45000)
    assert Consultation.query.count() == 3
    assert Appointment.query.count() == 8


def test_portal_is_not_cached_and_logs_out_after_2_minutes(records, client,
                                                           db, monkeypatch):
    """Decision 8: no-store on the portal; the kiosk signs out after 2
    minutes without use, and the chip shows the countdown."""
    now = {"t": NOW}
    monkeypatch.setattr(clock, "now_kst", lambda: now["t"])
    records.user.set_password(PASSWORD)
    db.session.commit()
    client.post("/login", data={"username": "P00001",
                                "password": PASSWORD})
    response = client.get("/portal/")
    assert response.headers["Cache-Control"] == "no-store"
    assert 'data-kiosk-timeout="120"' in response.get_data(as_text=True)
    now["t"] = NOW.replace(minute=2, second=1)
    response = client.get("/portal/")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


def test_portal_responds_within_2_seconds_with_5000_patients(records, db,
                                                             as_kim):
    """NFR-06: with the 5,000-patient seed, the portal opens in 2 seconds
    or less."""
    seed_patients(db, count=5000)
    as_kim.get("/portal/")  # warm-up: templates compiled once
    started = time.perf_counter()
    page = portal(as_kim)
    elapsed = time.perf_counter() - started
    assert "Acute bronchitis" in page
    assert elapsed <= 2.0, f"portal took {elapsed:.2f} s"
