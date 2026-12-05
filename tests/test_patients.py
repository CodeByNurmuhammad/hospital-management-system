"""US-04 register patient, US-05 search and edit (FR-05 to FR-08).
Increment 0 adds tests for the seed helpers and Patient.history()."""
from datetime import date, datetime

from models import Patient, User
from seed_fake_data import (add_appointment, add_consultation,
                            fake_korean_name, seed_patients)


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
