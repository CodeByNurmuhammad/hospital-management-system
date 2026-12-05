"""Bill: one per Completed appointment, whole KRW. Unpaid -> Paid, and
Paid is final; there are no refunds (FR-16, FR-17)."""
from models import db


class Bill(db.Model):
    __tablename__ = "bills"
    __table_args__ = (
        db.CheckConstraint("amount BETWEEN 1 AND 10000000",
                           name="ck_bill_amount"),
        db.CheckConstraint("status IN ('Unpaid', 'Paid')",
                           name="ck_bill_status"),
    )

    id = db.Column(db.Integer, primary_key=True)
    appointment_id = db.Column(db.Integer,
                               db.ForeignKey("appointments.id"),
                               unique=True, nullable=False)
    amount = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(10), nullable=False, default="Unpaid")
    paid_date = db.Column(db.Date)

    appointment = db.relationship("Appointment", back_populates="bill")

    def mark_paid(self, today):
        """Unpaid -> Paid, saving the payment date (FR-17)."""
        if self.status != "Unpaid":
            raise ValueError("This bill is already Paid")
        self.status = "Paid"
        self.paid_date = today

    def update_amount(self, amount):
        """Change the amount, only while Unpaid (FR-16)."""
        if self.status != "Unpaid":
            raise ValueError("A Paid bill can't be changed")
        self.amount = amount

    def __repr__(self):
        return f"<Bill {self.id} {self.amount} {self.status}>"
