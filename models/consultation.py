"""Consultation (one per appointment) and its Prescriptions."""
from datetime import timedelta

from models import db


class Consultation(db.Model):
    __tablename__ = "consultations"

    id = db.Column(db.Integer, primary_key=True)
    appointment_id = db.Column(db.Integer,
                               db.ForeignKey("appointments.id"),
                               unique=True, nullable=False)
    diagnosis = db.Column(db.Text, nullable=False)
    notes = db.Column(db.Text, nullable=False, default="")

    appointment = db.relationship("Appointment",
                                  back_populates="consultation")
    prescriptions = db.relationship("Prescription",
                                    back_populates="consultation",
                                    order_by="Prescription.id")

    def add_prescription(self, medicine, dose, days):
        """Add one prescription line to this consultation."""
        prescription = Prescription(medicine=medicine, dose=dose, days=days)
        self.prescriptions.append(prescription)
        return prescription

    def __repr__(self):
        return f"<Consultation {self.id}>"


class Prescription(db.Model):
    __tablename__ = "prescriptions"
    __table_args__ = (
        db.CheckConstraint("days >= 1", name="ck_prescription_days"),
    )

    id = db.Column(db.Integer, primary_key=True)
    consultation_id = db.Column(db.Integer,
                                db.ForeignKey("consultations.id"),
                                nullable=False)
    medicine = db.Column(db.String(100), nullable=False)
    dose = db.Column(db.String(100), nullable=False)
    days = db.Column(db.Integer, nullable=False)

    consultation = db.relationship("Consultation",
                                   back_populates="prescriptions")

    def is_current(self, today):
        """True while the course is running. Day 1 is the visit day, so
        5 days from 7 Dec means up to and including 11 Dec."""
        first_day = self.consultation.appointment.start.date()
        last_day = first_day + timedelta(days=self.days - 1)
        return first_day <= today <= last_day

    def __repr__(self):
        return f"<Prescription {self.medicine} {self.days}d>"
