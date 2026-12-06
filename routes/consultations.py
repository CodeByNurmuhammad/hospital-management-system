"""The doctor's today list, patient history and recording a visit
(FR-13 to FR-15). US-08 builds the today list, US-09 the history and
recording. The FR-15 rules live in ConsultationService."""
from flask import (Blueprint, abort, flash, redirect, render_template,
                   url_for)
from flask_wtf import FlaskForm
from wtforms import StringField, TextAreaField

from routes.appointments import day_timeline
from services import clock
from services.access import AccessCheck
from services.booking import AppointmentService
from services.consultation import (PRESCRIPTION_ROWS, ConsultationError,
                                   ConsultationService)
from services.patients import PatientService
from services.staff import StaffService

bp = Blueprint("consultations", __name__, url_prefix="/consultations")
access = AccessCheck()
appointments = AppointmentService()
consultations = ConsultationService()
patients = PatientService()
staff = StaffService()


class VisitForm(FlaskForm):
    # No "required" checks here: ConsultationService names every wrong
    # field at once (FR-15).
    diagnosis = TextAreaField("Diagnosis")
    notes = TextAreaField("Notes (optional)")


# Five prescription rows: medicine_1, dose_1, days_1 ... days_5.
for _n in range(1, PRESCRIPTION_ROWS + 1):
    setattr(VisitForm, f"medicine_{_n}", StringField("Medicine"))
    setattr(VisitForm, f"dose_{_n}", StringField("Dose"))
    setattr(VisitForm, f"days_{_n}", StringField("Days"))


@bp.get("/today")
def today():
    """US-08: the doctor's own Booked appointments for today, sorted by
    time (FR-13)."""
    if access.current_role() != "Doctor":
        abort(403)
    doctor = staff.doctor_for(access.current_user())
    day = clock.today_kst()
    visits = appointments.todays_list(doctor, day)
    timeline = (day_timeline(day, visits, [doctor]) if doctor is not None
                else None)
    return render_template("consult.html", doctor=doctor, day=day,
                           visits=visits, timeline=timeline, is_today=True)


@bp.get("/patients/<int:patient_id>/history")
def history(patient_id):
    """US-09: any patient's consultations, newest first (FR-14)."""
    if access.current_role() != "Doctor":
        abort(403)
    patient = patients.get(patient_id) or abort(404)
    return render_template("history.html", patient=patient,
                           visits=consultations.history(patient))


@bp.route("/<int:appointment_id>/record", methods=["GET", "POST"])
def record(appointment_id):
    """US-09: record diagnosis, notes and prescription for the doctor's
    own Booked appointment today; it becomes Completed (FR-15)."""
    if access.current_role() != "Doctor":
        abort(403)
    appointment = appointments.get(appointment_id) or abort(404)
    doctor = staff.doctor_for(access.current_user())
    if doctor is None or appointment.doctor_id != doctor.id:
        abort(403)  # only the doctor's own appointments (Section 3.2)
    form = VisitForm()
    rows = [(form[f"medicine_{n}"], form[f"dose_{n}"], form[f"days_{n}"])
            for n in range(1, PRESCRIPTION_ROWS + 1)]
    errors = []
    try:
        consultations.check_can_record(doctor, appointment,
                                       clock.today_kst())
    except ConsultationError as e:
        flash(str(e), "error")
        return redirect(url_for("consultations.today"))
    if form.validate_on_submit():
        try:
            consultations.record_visit(
                doctor, appointment, clock.today_kst(), form.diagnosis.data,
                form.notes.data,
                [tuple(field.data for field in row) for row in rows])
        except ConsultationError as e:
            errors = e.errors
        else:
            flash(f"Visit recorded: {appointment.patient.name}, "
                  f"{appointment.start:%H:%M}–{appointment.end:%H:%M}. "
                  f"The appointment is Completed.", "success")
            return redirect(url_for("consultations.today"))
    return render_template("record_visit.html", form=form, rows=rows,
                           appointment=appointment, errors=errors)
