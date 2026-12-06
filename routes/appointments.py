"""Booking, cancelling and today's list (FR-09 to FR-13). US-06 to US-08.

First draft (Section 8.1): the booking and cancel rules sit inside this
route for now. Refactoring 1 moves them into AppointmentService, so the
route only connects the page to the service; until then this file
imports models, which the layering test forbids from the end of
Increment 3."""
from datetime import date, datetime, time, timedelta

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
HOUR_PX = 96  # day timeline: 1 hour = 96 px (DESIGN.md §5)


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
            return redirect(url_for("appointments.day",
                                    date=start.date().isoformat()))
    return render_template("booking.html", form=form, error=error)


@bp.get("/")
def day():
    """US-07: one day's appointments, as a timeline and a table with a
    Cancel link on each Booked visit (FR-12)."""
    if access.current_role() != "Receptionist":
        abort(403)
    shown = day_from(request.args.get("date"))
    first = datetime.combine(shown, time())
    appointments = (Appointment.query
                    .filter(Appointment.start >= first,
                            Appointment.start < first + timedelta(days=1))
                    .order_by(Appointment.start, Appointment.id)
                    .all())
    return render_template(
        "appointments_day.html", day=shown, appointments=appointments,
        timeline=day_timeline(shown, appointments, staff.list_doctors()),
        previous_day=shown - timedelta(days=1),
        next_day=shown + timedelta(days=1),
        is_today=shown == clock.today_kst())


@bp.route("/<int:appointment_id>/cancel", methods=["GET", "POST"])
def cancel(appointment_id):
    """US-07: cancel a Booked appointment, also a past one (a no-show);
    the time is free again (FR-12). GET asks first, POST cancels."""
    if access.current_role() != "Receptionist":
        abort(403)
    appointment = db.session.get(Appointment, appointment_id) or abort(404)
    back = url_for("appointments.day",
                   date=appointment.start.date().isoformat())
    if appointment.status != "Booked":
        flash(f"This appointment is {appointment.status} and can't be "
              f"cancelled.", "error")
        return redirect(back)
    if request.method == "GET":
        return render_template("cancel_confirm.html",
                               appointment=appointment,
                               when=describe(appointment), back=back)
    appointment.cancel()  # Booked -> Cancelled (Figure 4.5)
    db.session.commit()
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


def day_timeline(shown, appointments, doctors):
    """Columns and blocks for the day timeline (DESIGN.md §5), used by
    the day page (US-07) and the doctor's today list (US-08). One column
    per doctor given (plus any doctor with a visit that day); the hours
    run from the earliest doctor start to the latest doctor end
    (decision 47). Cancelled visits are only in the table, so a slot that
    was booked again shows one block."""
    doctors = {d.id: d for d in doctors}
    for a in appointments:
        doctors.setdefault(a.doctor_id, a.doctor)
    if not doctors:
        return None
    columns = sorted(doctors.values(), key=lambda d: d.name)
    first_hour = min(d.start_time.hour for d in columns)
    last_hour = max(d.end_time.hour + (d.end_time.minute > 0)
                    for d in columns)
    top = datetime.combine(shown, time(first_hour))

    def px(moment):
        return round((moment - top).total_seconds() / 3600 * HOUR_PX)

    def at(clock_time):
        return datetime.combine(shown, clock_time)

    return {
        "hours": [(f"{h:02d}:00", (h - first_hour) * HOUR_PX)
                  for h in range(first_hour, last_hour)],
        "height": (last_hour - first_hour) * HOUR_PX,
        "now_px": px(clock.now_kst()),
        "columns": [{
            "doctor": d,
            "off_before": px(at(d.start_time)),
            "off_after": px(at(d.end_time)),
            "blocks": [{"appointment": a, "top": px(a.start),
                        "height": px(a.end) - px(a.start)}
                       for a in appointments
                       if a.doctor_id == d.id and a.status != "Cancelled"],
        } for d in columns],
    }


def describe(appointment):
    """'Fri 11 Dec 2026, 10:00–10:30' for the confirmation message."""
    start, end = appointment.start, appointment.end
    return (f"{start:%a} {start.day} {start:%b %Y}, "
            f"{start:%H:%M}–{end:%H:%M}")
