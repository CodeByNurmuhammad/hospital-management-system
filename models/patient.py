"""Patient: personal details. The name comes from User, and the patient
number (P00001) is also the portal username (FR-05, FR-06)."""
from models import db


class Patient(db.Model):
    __tablename__ = "patients"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"),
                        unique=True, nullable=False)
    patient_number = db.Column(db.String(6), unique=True, nullable=False)
    birth_date = db.Column(db.Date, nullable=False)
    phone = db.Column(db.String(13), nullable=False, index=True)
    gender = db.Column(db.String(10))
    address = db.Column(db.String(200))

    user = db.relationship("User")
    appointments = db.relationship("Appointment", back_populates="patient")

    @property
    def name(self):
        return self.user.name

    def history(self):
        """This patient's consultations, newest first (FR-14)."""
        from models.appointment import Appointment
        from models.consultation import Consultation
        return (Consultation.query
                .join(Appointment)
                .filter(Appointment.patient_id == self.id)
                .order_by(Appointment.start.desc())
                .all())

    def __repr__(self):
        return f"<Patient {self.patient_number}>"
