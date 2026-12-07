"""Bills (FR-16, FR-17), Receptionist only. Built in US-10.

A Completed visit on the day page links here. The rules live in
BillingService; the route only connects the page to it."""
from flask import (Blueprint, abort, flash, redirect, render_template,
                   request, url_for)
from flask_wtf import FlaskForm
from wtforms import StringField

from services.access import require_role
from services.billing import BillingError, BillingService
from services.booking import AppointmentService

bp = Blueprint("billing", __name__, url_prefix="/bills")
appointments = AppointmentService()
bills = BillingService()


class AmountForm(FlaskForm):
    # No "required" check here: BillingService names the problem (A3).
    amount = StringField("Amount (KRW)")


@bp.route("/new/<int:appointment_id>", methods=["GET", "POST"])
@require_role("Receptionist")
def create(appointment_id):
    """US-10: one bill for a Completed appointment (FR-16)."""
    appointment = appointments.get(appointment_id) or abort(404)
    if appointment.bill is not None:
        return redirect(url_for("billing.detail",
                                bill_id=appointment.bill.id))
    try:
        bills.check_can_bill(appointment)
    except BillingError as e:
        flash(str(e), "error")
        return redirect(day_of(appointment))
    form = AmountForm()
    error = None
    if form.validate_on_submit():
        try:
            bill = bills.create(appointment, form.amount.data)
        except BillingError as e:
            error = str(e)
        else:
            flash(f"Bill saved: {bill.amount:,} KRW, Unpaid.", "success")
            return redirect(url_for("billing.detail", bill_id=bill.id))
    return render_template("bill.html", appointment=appointment, bill=None,
                           form=form, error=error, back=day_of(appointment))


@bp.get("/<int:bill_id>")
@require_role("Receptionist")
def detail(bill_id):
    """US-10: the bill, with Change amount and Mark paid while Unpaid."""
    bill = bills.get(bill_id) or abort(404)
    form = AmountForm(amount=f"{bill.amount:,}")
    return render_template("bill.html", appointment=bill.appointment,
                           bill=bill, form=form, error=None,
                           back=day_of(bill.appointment))


@bp.post("/<int:bill_id>/amount")
@require_role("Receptionist")
def change_amount(bill_id):
    """US-10: a new amount, only while Unpaid (FR-16)."""
    bill = bills.get(bill_id) or abort(404)
    form = AmountForm()
    if form.validate_on_submit():
        try:
            bills.update_amount(bill, form.amount.data)
        except BillingError as e:
            return render_template("bill.html", appointment=bill.appointment,
                                   bill=bill, form=form, error=str(e),
                                   back=day_of(bill.appointment))
        flash(f"Amount changed: {bill.amount:,} KRW.", "success")
    return redirect(url_for("billing.detail", bill_id=bill.id))


@bp.route("/<int:bill_id>/pay", methods=["GET", "POST"])
@require_role("Receptionist")
def pay(bill_id):
    """US-10: mark the bill Paid with today's date; Paid is final
    (FR-17). GET asks first, POST pays, like cancelling a visit."""
    bill = bills.get(bill_id) or abort(404)
    try:
        if request.method == "GET":
            bills.check_can_pay(bill)
            return render_template("pay_confirm.html", bill=bill,
                                   appointment=bill.appointment,
                                   back=url_for("billing.detail",
                                                bill_id=bill.id))
        bills.mark_paid(bill)
    except BillingError as e:
        flash(str(e), "error")
    else:
        flash(f"Paid: {bill.amount:,} KRW on "
              f"{bill.paid_date:%a} {bill.paid_date.day} "
              f"{bill.paid_date:%b %Y}.", "success")
    return redirect(url_for("billing.detail", bill_id=bill.id))


def day_of(appointment):
    """The day page of the appointment's date."""
    return url_for("appointments.day",
                   date=appointment.start.date().isoformat())
