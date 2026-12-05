"""Fake data for MediCore HMS: the only data source for the demo and the
tests (NFR-05). Every name, phone number and address here is invented.

Run it once after `flask create-admin`:

    python seed_fake_data.py              # demo doctors + 5,000 patients
    python seed_fake_data.py --patients 0 # demo doctors only

The add_* helpers are also used by tests/conftest.py, so the tests and
the demo build their data the same way.

Kim Min-jun is NOT created here: she is registered live in the demo.
"""
import argparse
import random
from datetime import date, time, timedelta

from werkzeug.security import generate_password_hash

from models import (Appointment, Bill, Consultation, Doctor, Patient, User,
                    db)

# A fake, publicly known temporary password. Every seeded account must
# change it at first login (FR-21).
FAKE_TEMP_PASSWORD = "Temp-pass-1234"

FAMILY_NAMES = ("Kim", "Lee", "Park", "Choi", "Jung", "Kang", "Cho", "Yoon",
                "Jang", "Lim", "Han", "Oh", "Seo", "Shin", "Kwon", "Hwang",
                "Ahn", "Song", "Yoo", "Hong")
GIVEN_SYLLABLES = ("Min", "Jun", "Seo", "Ji", "Hyun", "Woo", "Yeon", "Eun",
                   "Soo", "Ha", "Do", "Yun", "Jae", "Hye", "Sung", "Young",
                   "Ho", "Na", "Rin", "Bin", "Gyu", "Won", "Ah", "Hee")
DISTRICTS = ("Busanjin-gu", "Haeundae-gu", "Suyeong-gu", "Nam-gu", "Dong-gu",
             "Yeonje-gu", "Saha-gu", "Buk-gu")
GENDERS = ("Female", "Male", None)
RESERVED_NAMES = {"Kim Min-jun"}  # registered live in the demo


# --- small helpers -------------------------------------------------------

def patient_number(n):
    """1 -> 'P00001'."""
    return f"P{n:05d}"


def next_patient_number(db):
    """The next free patient number, e.g. 'P00003' after P00002."""
    last = db.session.query(db.func.max(Patient.patient_number)).scalar()
    return patient_number(int(last[1:]) + 1 if last else 1)


def fake_korean_name(rng):
    """A made-up name in the 'Family Given-name' form, e.g. 'Park Seo-yeon'."""
    while True:
        first, second = rng.sample(GIVEN_SYLLABLES, 2)
        name = f"{rng.choice(FAMILY_NAMES)} {first}-{second.lower()}"
        if name not in RESERVED_NAMES:
            return name


def fake_phone(rng):
    return f"010-{rng.randint(0, 9999):04d}-{rng.randint(0, 9999):04d}"


def fake_birth_date(rng):
    return date(1940, 1, 1) + timedelta(days=rng.randint(0, 365 * 84))


def fake_address(rng):
    return f"{rng.randint(1, 300)} {rng.choice(DISTRICTS)}, Busan"


# --- reusable add_* helpers (used by tests/conftest.py) -----------------

def add_user(db, username, name, role, password=FAKE_TEMP_PASSWORD,
             must_change_password=True, password_hash=None):
    """Add one login account. password_hash lets the bulk seed reuse one
    hash instead of hashing 5,000 times."""
    user = User(username=username, name=name, role=role,
                password_hash=password_hash
                or generate_password_hash(password),
                must_change_password=must_change_password)
    db.session.add(user)
    db.session.flush()
    return user


def add_doctor(db, name, specialty="Family medicine",
               start_time=time(9, 0), end_time=time(17, 0), username=None,
               password=FAKE_TEMP_PASSWORD):
    """Add a doctor with their own Doctor login."""
    username = username or name.lower().replace(" ", ".").replace("-", "")
    user = add_user(db, username, name, "Doctor", password)
    doctor = Doctor(user=user, specialty=specialty, start_time=start_time,
                    end_time=end_time)
    db.session.add(doctor)
    db.session.flush()
    return doctor


def add_patient(db, name, birth_date, phone, gender=None, address=None,
                password=FAKE_TEMP_PASSWORD, password_hash=None):
    """Add a patient and their portal login; the patient number is also
    the username (FR-06)."""
    number = next_patient_number(db)
    user = add_user(db, number, name, "Patient", password,
                    password_hash=password_hash)
    patient = Patient(user=user, patient_number=number,
                      birth_date=birth_date, phone=phone, gender=gender,
                      address=address)
    db.session.add(patient)
    db.session.flush()
    return patient


def add_appointment(db, patient, doctor, start, length=30, status="Booked"):
    """Add an appointment directly, without the booking rules. Tests of
    the rules go through AppointmentService instead."""
    appointment = Appointment(patient=patient, doctor=doctor, start=start,
                              length=length, status=status)
    db.session.add(appointment)
    db.session.flush()
    return appointment


def add_consultation(db, appointment, diagnosis, notes="",
                     prescriptions=()):
    """Add a consultation; prescriptions is a list of
    (medicine, dose, days) tuples."""
    consultation = Consultation(appointment=appointment,
                                diagnosis=diagnosis, notes=notes)
    for medicine, dose, days in prescriptions:
        consultation.add_prescription(medicine, dose, days)
    db.session.add(consultation)
    db.session.flush()
    return consultation


def add_bill(db, appointment, amount, status="Unpaid", paid_date=None):
    bill = Bill(appointment=appointment, amount=amount, status=status,
                paid_date=paid_date)
    db.session.add(bill)
    db.session.flush()
    return bill


# --- whole seeds ---------------------------------------------------------

def seed_demo(db):
    """The two fake doctors of the demo clinic."""
    lee = add_doctor(db, "Lee Jun-ho", "Family medicine",
                     time(9, 0), time(17, 0), username="lee.junho")
    han = add_doctor(db, "Han Mi-rae", "Pediatrics",
                     time(10, 0), time(18, 0), username="han.mirae")
    db.session.commit()
    return lee, han


def seed_patients(db, count=5000, seed=2026):
    """count fake patients (NFR-06). The same seed gives the same people
    every run. All of them share ONE temporary-password hash, because
    hashing 5,000 times would take minutes; this is fake data only and
    each account must still change its password at first login."""
    rng = random.Random(seed)
    shared_hash = generate_password_hash(FAKE_TEMP_PASSWORD)
    patients = []
    for _ in range(count):
        patients.append(add_patient(
            db, fake_korean_name(rng), fake_birth_date(rng), fake_phone(rng),
            gender=rng.choice(GENDERS), address=fake_address(rng),
            password_hash=shared_hash))
    db.session.commit()
    return patients


def main(argv=None):
    from app import create_app

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--patients", type=int, default=5000,
                        help="how many fake patients to add (default 5000)")
    args = parser.parse_args(argv)

    app = create_app()
    with app.app_context():
        if Doctor.query.count() == 0:
            seed_demo(db)
            print("Added fake doctors Lee Jun-ho and Han Mi-rae.")
        else:
            print("Doctors already exist; skipped the demo doctors.")
        if args.patients and Patient.query.count() == 0:
            seed_patients(db, args.patients)
            print(f"Added {args.patients} fake patients.")
        else:
            print("Patients already exist or --patients 0; skipped them.")
        print(f"Temporary password for every seeded account: "
              f"{FAKE_TEMP_PASSWORD}")


if __name__ == "__main__":
    main()
