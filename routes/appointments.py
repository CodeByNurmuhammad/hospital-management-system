"""Booking, cancelling and today's list (FR-09 to FR-13). US-06 to US-08.

First draft (Section 8.1): the booking rules sit inside this route for
now. Refactoring 1 moves them into AppointmentService, so the route only
connects the page to the service; until then this file imports models,
which the layering test forbids from the end of Increment 3."""
from datetime import datetime, timedelta

from flask import (Blueprint, abort, flash, redirect, render_template,
                   request, url_for)
from flask_wtf import FlaskForm
from wtforms import (DateField, SelectChoice, SelectField, StringField,
                     TimeField)
from wtforms.validators import InputRequired

from models import Appointment, db
from models.appointment import LENGTHS
from services import clock
from services.access import AccessCheck
from services.patients import PatientService
from services.staff import StaffService

bp = Blueprint("appointments", __name__, url_prefix="/appointments")
access = AccessCheck()
patients = PatientService()
staff = StaffService()

MAX_DAYS_AHEAD = 60  # FR-11


class BookingForm(FlaskForm):
    patient = StringField("Patient number", validators=[InputRequired()])
    doctor = SelectField("Doctor", coerce=int,
                         validators=[InputRequired()])
    date = DateField("Date", validators=[InputRequired()])
    time = TimeField("Start time", validators=[InputRequired()])
    length = SelectField("Length", coerce=int, default=30,
                         choices=[SelectChoice(n, f"{n} minutes")
                                  for n in LENGTHS])


@bp.route("/new", methods=["GET", "POST"])
def book():
    """US-06: book a patient with a doctor (FR-09 to FR-11)."""
    if access.current_role() != "Receptionist":
        abort(403)
    doctors = staff.list_doctors()
    form = BookingForm()
    form.doctor.choices = [SelectChoice(d.id, f"{d.name} ({d.specialty})")
                           for d in doctors]
    if request.method == "GET" and request.args.get("patient"):
        form.patient.data = request.args["patient"]
    error = None
    if form.validate_on_submit():
        patient = patients.get_by_number(form.patient.data)
        doctor = next(d for d in doctors if d.id == form.doctor.data)
        start = datetime.combine(form.date.data, form.time.data)
        length = form.length.data
        last_day = clock.today_kst() + timedelta(days=MAX_DAYS_AHEAD)
        if patient is None:
            error = "Patient number: no patient has this number."
        elif start < clock.now_kst():  # also earlier today
            error = "Time is in the past. Pick a later time."
        elif start.weekday() >= 5:  # 5 = Saturday, 6 = Sunday
            error = "Closed on Saturday and Sunday. Pick a weekday."
        elif start.date() > last_day:  # calendar dates (decision 2)
            error = (f"More than 60 days ahead. Pick a date up to "
                     f"{last_day.day} {last_day:%b %Y}.")
        elif not doctor.in_hours(start, length):
            error = (f"Outside working hours. {doctor.name} works "
                     f"{doctor.start_time:%H:%M}–{doctor.end_time:%H:%M}, "
                     f"and the whole visit must end by then.")
        elif Appointment.find_overlap(doctor, start, length):
            error = "Doctor already booked"
        elif Appointment.find_patient_overlap(patient, start, length):
            error = "Patient already booked"
        else:
            appointment = Appointment(patient=patient, doctor=doctor,
                                      start=start, length=length)
            db.session.add(appointment)
            db.session.commit()
            flash(f"Booked: {patient.name} with {doctor.name}, "
                  f"{describe(appointment)}.", "success")
            return redirect(url_for("appointments.book"))
    return render_template("booking.html", form=form, error=error)


def describe(appointment):
    """'Fri 11 Dec 2026, 10:00–10:30' for the confirmation message."""
    start, end = appointment.start, appointment.end
    return (f"{start:%a} {start.day} {start:%b %Y}, "
            f"{start:%H:%M}–{end:%H:%M}")
