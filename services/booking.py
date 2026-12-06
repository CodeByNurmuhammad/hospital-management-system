"""AppointmentService, the Facade for booking (FR-09 to FR-13, Section
6.1). One call, book(p, d, t, length), runs the four steps in order:
1 a valid date (check_date), 2 the doctor's working hours
(Doctor.in_hours), 3 no overlap of the doctor or the patient
(Appointment.find_overlap, find_patient_overlap), 4 save as Booked.
Steps 3 and 4 run in one write transaction (BEGIN IMMEDIATE, Section
5.2), so two overlapping bookings can't both succeed.

Refactoring 1 (Section 8.1) moved the booking and cancel rules here from
routes/appointments.py; the route only connects the page to this
service."""
from datetime import datetime, time, timedelta

from models import Appointment
from models import db as default_db
from models.appointment import LENGTHS
from services import clock

MAX_DAYS_AHEAD = 60  # FR-11, counted in calendar dates (decision 2)

__all__ = ["AppointmentService", "BookingError", "LENGTHS",
           "MAX_DAYS_AHEAD"]


class BookingError(Exception):
    """A booking or a cancel was refused; the message says why."""


class AppointmentService:
    def __init__(self, db=None):
        # Routes call AppointmentService() without db: they never import
        # models.
        self.db = db or default_db

    # --- book (US-06, FR-09 to FR-11) ------------------------------------

    def book(self, patient, doctor, start, length=30):
        """Save a Booked appointment or raise BookingError, e.g. "Time is
        in the past", "Outside working hours", "Doctor already booked" or
        "Patient already booked" (Figure 4.3)."""
        self.check_date(start)
        if not doctor.in_hours(start, length):
            raise BookingError(
                f"Outside working hours. {doctor.name} works "
                f"{doctor.start_time:%H:%M}–{doctor.end_time:%H:%M}, and "
                f"the whole visit must end by then.")
        # The overlap checks and the insert share one write transaction:
        # every transaction starts with BEGIN IMMEDIATE (models/__init__).
        if Appointment.find_overlap(doctor, start, length):
            raise BookingError("Doctor already booked")
        if Appointment.find_patient_overlap(patient, start, length):
            raise BookingError("Patient already booked")
        appointment = Appointment(patient=patient, doctor=doctor,
                                  start=start, length=length)
        self.db.session.add(appointment)
        self.db.session.commit()
        return appointment

    def check_date(self, start):
        """BookingError for a past time (also earlier today), a weekend or
        more than 60 calendar days ahead (FR-11)."""
        if start < clock.now_kst():
            raise BookingError("Time is in the past. Pick a later time.")
        if start.weekday() >= 5:  # 5 = Saturday, 6 = Sunday
            raise BookingError(
                "Closed on Saturday and Sunday. Pick a weekday.")
        last_day = clock.today_kst() + timedelta(days=MAX_DAYS_AHEAD)
        if start.date() > last_day:
            raise BookingError(
                f"More than 60 days ahead. Pick a date up to "
                f"{last_day.day} {last_day:%b %Y}.")

    # --- cancel (US-07, FR-12) -------------------------------------------

    def check_cancel(self, appointment):
        """BookingError unless the appointment is Booked. A past Booked
        visit (a no-show) may be cancelled (FR-12, A6)."""
        if appointment.status != "Booked":
            raise BookingError(
                f"This appointment is {appointment.status} and can't be "
                f"cancelled.")

    def cancel(self, appointment):
        """Booked -> Cancelled; any other status raises BookingError. The
        time is free again."""
        self.check_cancel(appointment)
        appointment.cancel()
        self.db.session.commit()

    # --- reading ---------------------------------------------------------

    def get(self, appointment_id):
        """One appointment, or None."""
        return self.db.session.get(Appointment, appointment_id)

    def day_list(self, day):
        """Every appointment on the day, any doctor and any status, by
        time (US-07 day page)."""
        first = datetime.combine(day, time())
        return (Appointment.query
                .filter(Appointment.start >= first,
                        Appointment.start < first + timedelta(days=1))
                .order_by(Appointment.start, Appointment.id)
                .all())

    def todays_list(self, doctor, today):
        """The doctor's Booked appointments on the day today, sorted by
        time (FR-13, decision 1: Booked only)."""
        if doctor is None:
            return []
        first = datetime.combine(today, time())
        return (Appointment.query
                .filter(Appointment.doctor_id == doctor.id,
                        Appointment.status == "Booked",
                        Appointment.start >= first,
                        Appointment.start < first + timedelta(days=1))
                .order_by(Appointment.start)
                .all())

    def upcoming(self, patient, now):
        """The patient's Booked appointments from now on, soonest first
        (US-11 portal)."""
        return (Appointment.query
                .filter(Appointment.patient_id == patient.id,
                        Appointment.status == "Booked",
                        Appointment.start >= now)
                .order_by(Appointment.start)
                .all())

    def clinic_day(self, day):
        """Every appointment of the day that is not Cancelled, any doctor,
        by time (US-12 dashboard, decision 62). Unlike a doctor's list
        (decision 1: Booked only), Completed visits count too."""
        first = datetime.combine(day, time())
        return (Appointment.query
                .filter(Appointment.status != "Cancelled",
                        Appointment.start >= first,
                        Appointment.start < first + timedelta(days=1))
                .order_by(Appointment.start, Appointment.id)
                .all())
