"""ConsultationService: a patient's history and recording a visit
(FR-14, FR-15). Built in US-09."""
from models import Consultation
from models import db as default_db

MAX_DIAGNOSIS = 1000
MAX_NOTES = 2000
MAX_MEDICINE = 100  # the column sizes of Prescription
MAX_DOSE = 100
MAX_DAYS = 365
PRESCRIPTION_ROWS = 5  # rows on the form; empty rows are skipped


class ConsultationError(Exception):
    """A visit can't be recorded; the message says why. errors lists each
    wrong field on its own, for the form."""

    def __init__(self, message, errors=None):
        super().__init__(message)
        self.errors = errors or [message]


class ConsultationService:
    def __init__(self, db=None):
        # Routes call ConsultationService() without db: they never import
        # models.
        self.db = db or default_db

    def history(self, patient):
        """The patient's consultations, newest first (FR-14). Any doctor
        may read any patient's history (Section 3.2)."""
        return patient.history()

    def current_prescriptions(self, patient, today):
        """The patient's medicines still running today, as (prescription,
        day) pairs: day 1 is the visit day, so "Day 3 of 5" (US-11,
        decision 3). Newest visit first."""
        current = []
        for consultation in patient.history():
            first_day = consultation.appointment.start.date()
            for line in consultation.prescriptions:
                if line.is_current(today):
                    current.append((line, (today - first_day).days + 1))
        return current

    def check_can_record(self, doctor, appointment, today):
        """Raise ConsultationError unless the doctor may record this visit
        now: their own appointment, on its date, while it is Booked
        (FR-15, A6)."""
        if doctor is None or appointment.doctor_id != doctor.id:
            raise ConsultationError("This is another doctor's appointment.")
        if appointment.status != "Booked":
            raise ConsultationError(
                f"This appointment is {appointment.status} and can't be "
                f"recorded.")
        day = appointment.start.date()
        if day != today:
            raise ConsultationError(
                f"A visit is recorded on its own date "
                f"({day:%a} {day.day} {day:%b %Y}).")

    def record_visit(self, doctor, appointment, today, diagnosis, notes="",
                     prescriptions=()):
        """Save the diagnosis, notes and prescription lines, then set the
        appointment to Completed, in one transaction (FR-15).

        prescriptions is a list of (medicine, dose, days) as typed; rows
        that are completely empty are skipped. Every wrong field is named
        at once ("Prescription 2, days: ...").
        """
        self.check_can_record(doctor, appointment, today)
        diagnosis, notes, lines = self.clean(diagnosis, notes, prescriptions)
        consultation = Consultation(appointment=appointment,
                                    diagnosis=diagnosis, notes=notes)
        for medicine, dose, days in lines:
            consultation.add_prescription(medicine, dose, days)
        appointment.complete()  # Booked -> Completed (Figure 4.5)
        self.db.session.add(consultation)
        self.db.session.commit()
        return consultation

    def clean(self, diagnosis, notes, prescriptions):
        """Trim and check the form; return (diagnosis, notes, lines) or
        raise ConsultationError naming every wrong field."""
        errors = []
        diagnosis = (diagnosis or "").strip()
        notes = (notes or "").strip()
        if not diagnosis:
            errors.append("Diagnosis: please fill this in.")
        elif len(diagnosis) > MAX_DIAGNOSIS:
            errors.append(f"Diagnosis: use at most {MAX_DIAGNOSIS} "
                          f"characters.")
        if len(notes) > MAX_NOTES:
            errors.append(f"Notes: use at most {MAX_NOTES} characters.")
        lines = []
        for number, row in enumerate(prescriptions, start=1):
            medicine, dose, days = (str(v or "").strip() for v in row)
            if not (medicine or dose or days):
                continue  # an empty row
            name = f"Prescription {number}"
            if not medicine:
                errors.append(f"{name}, medicine: please fill this in.")
            elif len(medicine) > MAX_MEDICINE:
                errors.append(f"{name}, medicine: use at most "
                              f"{MAX_MEDICINE} characters.")
            if not dose:
                errors.append(f"{name}, dose: please fill this in.")
            elif len(dose) > MAX_DOSE:
                errors.append(f"{name}, dose: use at most {MAX_DOSE} "
                              f"characters.")
            if not (days.isdigit() and 1 <= int(days) <= MAX_DAYS):
                errors.append(f"{name}, days: use a whole number from 1 to "
                              f"{MAX_DAYS}.")
            else:
                lines.append((medicine, dose, int(days)))
        if errors:
            raise ConsultationError(" ".join(errors), errors)
        return diagnosis, notes, lines
