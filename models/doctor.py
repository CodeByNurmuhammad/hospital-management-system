"""Doctor: specialty and working hours. The name comes from User."""
from datetime import datetime, timedelta

from models import db


class Doctor(db.Model):
    __tablename__ = "doctors"
    __table_args__ = (
        # Decision: a doctor's start time must be before the end time.
        db.CheckConstraint("start_time < end_time", name="ck_doctor_hours"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"),
                        unique=True, nullable=False)
    specialty = db.Column(db.String(50), nullable=False)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)

    user = db.relationship("User")
    appointments = db.relationship("Appointment", back_populates="doctor")

    @property
    def name(self):
        return self.user.name

    def in_hours(self, t, length):
        """True if a visit starting at datetime t and lasting length
        minutes lies inside working hours. The whole visit must end by
        the end time (FR-11)."""
        day_start = datetime.combine(t.date(), self.start_time)
        day_end = datetime.combine(t.date(), self.end_time)
        return day_start <= t and t + timedelta(minutes=length) <= day_end

    def __repr__(self):
        return f"<Doctor {self.user_id} {self.specialty}>"
