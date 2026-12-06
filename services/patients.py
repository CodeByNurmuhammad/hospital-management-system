"""PatientService: register, search and edit patients (FR-05 to FR-08).

US-04 adds register(); US-05 adds search(), get() and update().
"""
import re

from models import Patient, User
from models import db as default_db
from services import clock
from services.staff import MAX_NAME_LENGTH, temporary_password

PHONE_PATTERN = re.compile(r"^010-\d{4}-\d{4}$")
GENDERS = ("Female", "Male")
MAX_ADDRESS_LENGTH = 200
SEARCH_LIMIT = 50  # decision 7


def escape_like(text):
    """Make % and _ in the search text match themselves."""
    return (text.replace("\\", "\\\\").replace("%", "\\%")
            .replace("_", "\\_"))


class PatientError(Exception):
    """A patient form was refused. errors maps each field to a message
    that names it, e.g. {"phone": "Phone: use the form 010-XXXX-XXXX."}."""

    def __init__(self, errors):
        self.errors = errors
        super().__init__(" ".join(errors.values()))


class DuplicatePatient(Exception):
    """Name, birth date and phone match patients already on record
    (FR-05). The form shows a warning and a "Save anyway" box
    (decision 6)."""

    def __init__(self, matches):
        self.matches = matches
        super().__init__("A patient with the same name, date of birth and "
                         "phone already exists.")


def patient_number(n):
    """1 -> 'P00001' (FR-05)."""
    return f"P{n:05d}"


class PatientService:
    def __init__(self, db=None):
        # Routes call PatientService() without db: they never import models.
        self.db = db or default_db

    # --- the rules for the personal details (FR-05, FR-08) ---------------

    def clean(self, name, birth_date, phone, gender=None, address=None):
        """Check every field and return the cleaned values, or raise
        PatientError naming each wrong field at once."""
        errors = {}
        name = (name or "").strip()
        if not name:
            errors["name"] = "Name: please fill this in."
        elif len(name) > MAX_NAME_LENGTH:
            errors["name"] = f"Name: use 1 to {MAX_NAME_LENGTH} characters."

        if birth_date is None:
            errors["birth_date"] = "Date of birth: please fill this in."
        elif birth_date > clock.today_kst():
            errors["birth_date"] = ("Date of birth: can't be in the "
                                    "future.")

        phone = (phone or "").strip()
        if not phone:
            errors["phone"] = "Phone: please fill this in."
        elif not PHONE_PATTERN.match(phone):
            errors["phone"] = "Phone: use the form 010-XXXX-XXXX."

        gender = (gender or "").strip() or None
        if gender is not None and gender not in GENDERS:
            errors["gender"] = "Gender: choose Female, Male or leave it empty."

        address = (address or "").strip() or None
        if address is not None and len(address) > MAX_ADDRESS_LENGTH:
            errors["address"] = (f"Address: use at most "
                                 f"{MAX_ADDRESS_LENGTH} characters.")

        if errors:
            raise PatientError(errors)
        return {"name": name, "birth_date": birth_date, "phone": phone,
                "gender": gender, "address": address}

    def find_duplicates(self, name, birth_date, phone, exclude=None):
        """Patients with exactly this name, birth date and phone."""
        query = (Patient.query.join(User)
                 .filter(User.name == name,
                         Patient.birth_date == birth_date,
                         Patient.phone == phone))
        if exclude is not None:
            query = query.filter(Patient.id != exclude.id)
        return query.order_by(Patient.patient_number).all()

    def next_patient_number(self):
        """The next free number, e.g. 'P00003' after 'P00002'."""
        last = self.db.session.query(
            self.db.func.max(Patient.patient_number)).scalar()
        return patient_number(int(last[1:]) + 1 if last else 1)

    # --- register (FR-05, FR-06, US-04) -----------------------------------

    def register(self, name, birth_date, phone, gender=None, address=None,
                 save_anyway=False):
        """Register a patient and create their portal login (A1).

        Raises PatientError for wrong fields and DuplicatePatient for a
        match, unless save_anyway is set. Saves the User and the Patient
        in one transaction and returns (patient, temporary password); the
        password goes on the printed welcome slip, only its hash is kept.
        """
        values = self.clean(name, birth_date, phone, gender, address)
        if not save_anyway:
            matches = self.find_duplicates(values["name"],
                                           values["birth_date"],
                                           values["phone"])
            if matches:
                raise DuplicatePatient(matches)

        number = self.next_patient_number()
        password = temporary_password()
        user = User(username=number, name=values["name"], role="Patient")
        user.set_password(password)
        user.must_change_password = True  # set_password clears it (FR-21)
        patient = Patient(user=user, patient_number=number,
                          birth_date=values["birth_date"],
                          phone=values["phone"], gender=values["gender"],
                          address=values["address"])
        self.db.session.add_all([user, patient])
        self.db.session.commit()
        return patient, password

    # --- search, view, edit (FR-07, FR-08, US-05) -------------------------

    def search(self, text, limit=SEARCH_LIMIT):
        """Patients whose name contains text, or whose phone contains it
        (with or without dashes), sorted by name (FR-07). Returns
        (the first `limit` patients, True if there are more); decision 7
        shows the first 50."""
        text = (text or "").strip()
        if not text:
            return [], False
        pattern = "%" + escape_like(text) + "%"
        conditions = [User.name.ilike(pattern, escape="\\"),
                      Patient.phone.like(pattern, escape="\\")]
        digits = text.replace("-", "")
        if digits.isdigit():
            conditions.append(self.db.func.replace(Patient.phone, "-", "")
                              .like("%" + digits + "%"))
        found = (Patient.query.join(User)
                 .filter(self.db.or_(*conditions))
                 .order_by(User.name, Patient.patient_number)
                 .limit(limit + 1)
                 .all())
        return found[:limit], len(found) > limit

    def get(self, patient_id):
        """One patient, or None."""
        return self.db.session.get(Patient, patient_id)

    def for_user(self, user):
        """The patient whose portal login this is, or None (US-11). The
        portal always starts from the logged-in user, never from an ID in
        the URL (FR-19)."""
        return Patient.query.filter_by(user_id=user.id).first()

    def get_by_number(self, number):
        """The patient with this patient number (P00001), or None. Small
        letters and spaces around it are allowed (US-06 booking form)."""
        number = (number or "").strip().upper()
        return Patient.query.filter_by(patient_number=number).first()

    def update(self, patient, name, birth_date, phone, gender=None,
               address=None, save_anyway=False):
        """Edit the personal details (FR-08) with the same rules as
        register. The patient number and login stay the same."""
        values = self.clean(name, birth_date, phone, gender, address)
        if not save_anyway:
            matches = self.find_duplicates(values["name"],
                                           values["birth_date"],
                                           values["phone"], exclude=patient)
            if matches:
                raise DuplicatePatient(matches)
        patient.user.name = values["name"]
        patient.birth_date = values["birth_date"]
        patient.phone = values["phone"]
        patient.gender = values["gender"]
        patient.address = values["address"]
        self.db.session.commit()
        return patient
