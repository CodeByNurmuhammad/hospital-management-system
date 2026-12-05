"""Appointment: one visit with one start (local KST datetime) and a
length of 30, 45 or 60 minutes. States: Booked -> Completed or
Cancelled; both are final (Figure 4.5)."""
from datetime import timedelta

from models import db

LENGTHS = (30, 45, 60)
LONGEST = max(LENGTHS)


class Appointment(db.Model):
    __tablename__ = "appointments"
    __table_args__ = (
        db.CheckConstraint("length IN (30, 45, 60)",
                           name="ck_appointment_length"),
        db.CheckConstraint(
            "status IN ('Booked', 'Completed', 'Cancelled')",
            name="ck_appointment_status"),
        db.Index("ix_appointment_doctor_start", "doctor_id", "start"),
        db.Index("ix_appointment_patient_start", "patient_id", "start"),
    )

    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("patients.id"),
                           nullable=False)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"),
                          nullable=False)
    start = db.Column(db.DateTime, nullable=False)
    length = db.Column(db.Integer, nullable=False, default=30)
    status = db.Column(db.String(10), nullable=False, default="Booked")

    patient = db.relationship("Patient", back_populates="appointments")
    doctor = db.relationship("Doctor", back_populates="appointments")
    consultation = db.relationship("Consultation", uselist=False,
                                   back_populates="appointment")
    bill = db.relationship("Bill", uselist=False,
                           back_populates="appointment")

    @property
    def end(self):
        return self.start + timedelta(minutes=self.length)

    def cancel(self):
        """Booked -> Cancelled; the slot is free again (FR-12)."""
        self._move("Cancelled")

    def complete(self):
        """Booked -> Completed (FR-15)."""
        self._move("Completed")

    def _move(self, new_status):
        if self.status != "Booked":
            raise ValueError(
                f"A {self.status} appointment can't become {new_status}")
        self.status = new_status

    @classmethod
    def _first_overlap(cls, column, owner_id, t, length):
        # Two visits overlap when each starts before the other ends.
        # SQL narrows the search with the index; Python checks the
        # exact end, because each visit has its own length.
        end = t + timedelta(minutes=length)
        candidates = (cls.query
                      .filter(column == owner_id,
                              cls.status == "Booked",
                              cls.start < end,
                              cls.start > t - timedelta(minutes=LONGEST))
                      .order_by(cls.start))
        for other in candidates:
            if other.end > t:
                return other
        return None

    @classmethod
    def find_overlap(cls, d, t, length):
        """The first Booked appointment of doctor d that overlaps
        [t, t + length), or None (FR-10)."""
        return cls._first_overlap(cls.doctor_id, d.id, t, length)

    @classmethod
    def find_patient_overlap(cls, p, t, length):
        """The first Booked appointment of patient p, with any doctor,
        that overlaps [t, t + length), or None (FR-10b)."""
        return cls._first_overlap(cls.patient_id, p.id, t, length)

    def __repr__(self):
        return f"<Appointment {self.id} {self.start} {self.status}>"
