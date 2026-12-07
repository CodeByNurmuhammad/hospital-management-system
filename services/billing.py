"""BillingService: create, edit and settle bills (FR-16, FR-17). Built in
US-10. Exactly one bill per Completed appointment, a whole KRW amount
from 1 to 10,000,000 (A3); Unpaid -> Paid, and Paid is final (no
refunds)."""
import re

from sqlalchemy.exc import IntegrityError

from models import Appointment, Bill
from models import db as default_db
from services import clock

MIN_AMOUNT = 1
MAX_AMOUNT = 10_000_000
AMOUNT_ERROR = "Amount: use a whole number of won from 1 to 10,000,000."
# Digits, optionally grouped with commas: 45000 or 45,000.
AMOUNT_PATTERN = re.compile(r"\d+|\d{1,3}(,\d{3})+")


class BillingError(Exception):
    """A bill was refused; the message says why."""


class BillingService:
    def __init__(self, db=None):
        # Routes call BillingService() without db: they never import models.
        self.db = db or default_db

    # --- the amount --------------------------------------------------------

    def parse_amount(self, text):
        """The whole KRW amount typed by the Receptionist, as an int.
        "45000" and "45,000" are both fine; anything else, or a value
        outside 1..10,000,000, raises BillingError (A3)."""
        text = str(text if text is not None else "").strip()
        if not AMOUNT_PATTERN.fullmatch(text):
            raise BillingError(AMOUNT_ERROR)
        amount = int(text.replace(",", ""))
        if not MIN_AMOUNT <= amount <= MAX_AMOUNT:
            raise BillingError(AMOUNT_ERROR)
        return amount

    # --- create, edit, pay (FR-16, FR-17) ---------------------------------

    def check_can_bill(self, appointment):
        """BillingError unless the appointment is Completed and has no
        bill yet (FR-16)."""
        if appointment.status != "Completed":
            raise BillingError(
                f"Only a Completed appointment can be billed; this one is "
                f"{appointment.status}.")
        if appointment.bill is not None:
            raise BillingError("This appointment already has a bill.")

    def create(self, appointment, amount_text):
        """One Unpaid bill for a Completed appointment. The check and the
        insert share one write transaction (BEGIN IMMEDIATE); the unique
        appointment_id column is the second guard."""
        amount = self.parse_amount(amount_text)
        self.check_can_bill(appointment)
        bill = Bill(appointment=appointment, amount=amount)
        self.db.session.add(bill)
        try:
            self.db.session.commit()
        except IntegrityError:
            self.db.session.rollback()
            raise BillingError("This appointment already has a bill.")
        return bill

    def update_amount(self, bill, amount_text):
        """Change the amount while the bill is Unpaid (FR-16)."""
        amount = self.parse_amount(amount_text)
        try:
            bill.update_amount(amount)
        except ValueError as e:  # a Paid bill (A6)
            raise BillingError(f"{e}.")
        self.db.session.commit()

    def check_can_pay(self, bill):
        """BillingError unless the bill is Unpaid, so the confirm page is
        only shown for a bill that can still be paid (FR-17)."""
        if bill.status != "Unpaid":
            raise BillingError("This bill is already Paid.")

    def mark_paid(self, bill):
        """Unpaid -> Paid with today's date as the payment date (FR-17).
        Paid is final."""
        try:
            bill.mark_paid(clock.today_kst())
        except ValueError as e:
            raise BillingError(f"{e}.")
        self.db.session.commit()

    # --- reading -----------------------------------------------------------

    def get(self, bill_id):
        """One bill, or None."""
        return self.db.session.get(Bill, bill_id)

    def bills_for(self, patient):
        """The patient's bills, newest visit first (US-11 portal)."""
        return (Bill.query.join(Appointment)
                .filter(Appointment.patient_id == patient.id)
                .order_by(Appointment.start.desc())
                .all())

    def unpaid_count(self):
        """How many bills are still Unpaid (US-12 dashboard)."""
        return Bill.query.filter_by(status="Unpaid").count()
