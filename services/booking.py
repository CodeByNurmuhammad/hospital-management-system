"""AppointmentService, the Facade for booking (FR-09 to FR-13).

US-08 adds todays_list(). The booking and cancel rules of US-06 and
US-07 still sit in routes/appointments.py; Refactoring 1 moves them here
(book(), check_date(), cancel())."""
from datetime import datetime, time, timedelta

from models import Appointment
from models import db as default_db


class BookingError(Exception):
    """A booking was refused; the message says why."""


class AppointmentService:
    def __init__(self, db=None):
        # Routes call AppointmentService() without db: they never import
        # models.
        self.db = db or default_db

    def get(self, appointment_id):
        """One appointment, or None."""
        return self.db.session.get(Appointment, appointment_id)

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
