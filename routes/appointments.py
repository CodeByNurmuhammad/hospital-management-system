"""Booking, cancelling and the day page (FR-09 to FR-12). US-06, US-07.

The route only connects the page to AppointmentService, the Facade that
holds the booking and cancel rules (Refactoring 1, Section 8.1)."""
from datetime import date, datetime, timedelta

from flask import (Blueprint, abort, flash, redirect, render_template,
                   request, url_for)
from flask_wtf import FlaskForm
from wtforms import (DateField, SelectChoice, SelectField, StringField,
                     TimeField)
from wtforms.validators import InputRequired

from routes.timeline import day_timeline
from services import clock
from services.access import require_role
from services.booking import (LENGTHS, MAX_DAYS_AHEAD, AppointmentService,
                              BookingError)
from services.patients import PatientService
from services.staff import StaffService

bp = Blueprint("appointments", __name__, url_prefix="/appointments")
appointments = AppointmentService()
patients = PatientService()
staff = StaffService()


def doctor_id(value):
    """The chosen doctor's id, or None for "Choose a doctor" (empty)."""
    return int(value) if value not in ("", None) else None


class BookingForm(FlaskForm):
    patient = StringField("Patient number", validators=[InputRequired()])
    doctor = SelectField("Doctor", coerce=doctor_id,
                         validators=[InputRequired()])
    date = DateField("Date", validators=[InputRequired()])
    time = TimeField("Start time", validators=[InputRequired()])
    length = SelectField("Length", coerce=int, default=30,
                         choices=[SelectChoice(n, f"{n} minutes")
                                  for n in LENGTHS])


@bp.route("/new", methods=["GET", "POST"])
@require_role("Receptionist")
def book():
    """US-06: book a patient with a doctor (FR-09 to FR-11). The day
    timeline of the chosen date sits next to the form (DESIGN.md §5)."""
    doctors = staff.list_doctors()
    form = BookingForm()
    form.doctor.choices = [SelectChoice("", "Choose a doctor")] + [
        SelectChoice(d.id, f"{d.name} ({d.specialty})") for d in doctors]
    if request.method == "GET":
        if request.args.get("patient"):
            form.patient.data = request.args["patient"]
        if request.args.get("date"):
            form.date.data = day_from(request.args["date"])
    error = None
    if form.validate_on_submit():
        patient = patients.get_by_number(form.patient.data)
        doctor = next(d for d in doctors if d.id == form.doctor.data)
        start = datetime.combine(form.date.data, form.time.data)
        if patient is None:
            error = "Patient number: no patient has this number."
        else:
            try:
                appointment = appointments.book(patient, doctor, start,
                                                form.length.data)
            except BookingError as e:
                error = str(e)
            else:
                flash(f"Booked: {patient.name} with {doctor.name}, "
                      f"{describe(appointment)}.", "success")
                return redirect(url_for("appointments.day",
                                        date=start.date().isoformat()))
    today = clock.today_kst()
    shown = form.date.data or today
    # The date picker offers only the days AppointmentService accepts
    # (FR-11); the service still checks every booking.
    date_range = {"min": today.isoformat(),
                  "max": (today + timedelta(days=MAX_DAYS_AHEAD)).isoformat()}
    return render_template(
        "booking.html", form=form, error=error, day=shown,
        date_range=date_range,
        timeline=day_timeline(shown, appointments.day_list(shown), doctors),
        is_today=shown == today)


@bp.get("/")
@require_role("Receptionist")
def day():
    """US-07: one day's appointments, as a timeline and a table with a
    Cancel link on each Booked visit (FR-12)."""
    shown = day_from(request.args.get("date"))
    visits = appointments.day_list(shown)
    return render_template(
        "appointments_day.html", day=shown, appointments=visits,
        timeline=day_timeline(shown, visits, staff.list_doctors()),
        previous_day=shown - timedelta(days=1),
        next_day=shown + timedelta(days=1),
        is_today=shown == clock.today_kst())


@bp.route("/<int:appointment_id>/cancel", methods=["GET", "POST"])
@require_role("Receptionist")
def cancel(appointment_id):
    """US-07: cancel a Booked appointment, also a past one (a no-show);
    the time is free again (FR-12). GET asks first, POST cancels."""
    appointment = appointments.get(appointment_id) or abort(404)
    back = url_for("appointments.day",
                   date=appointment.start.date().isoformat())
    try:
        if request.method == "GET":
            appointments.check_cancel(appointment)
            return render_template("cancel_confirm.html",
                                   appointment=appointment,
                                   when=describe(appointment), back=back)
        appointments.cancel(appointment)
    except BookingError as e:
        flash(str(e), "error")
        return redirect(back)
    flash(f"Cancelled: {appointment.patient.name} with "
          f"{appointment.doctor.name}, {describe(appointment)}. The time "
          f"is free again.", "success")
    return redirect(back)


def day_from(text):
    """The date in ?date=2026-12-11, or today if it is missing or
    wrong."""
    try:
        return date.fromisoformat(text or "")
    except ValueError:
        return clock.today_kst()


def describe(appointment):
    """'Fri 11 Dec 2026, 10:00–10:30' for the confirmation message."""
    start, end = appointment.start, appointment.end
    return (f"{start:%a} {start.day} {start:%b %Y}, "
            f"{start:%H:%M}–{end:%H:%M}")
