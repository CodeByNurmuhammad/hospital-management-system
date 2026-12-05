"""Patient pages (FR-05 to FR-08). Built in US-04 and US-05.

Search: Receptionist and Doctor (FR-07). Register, view and edit:
Receptionist only (FR-05, FR-08). Every route checks the role itself
until Refactoring 2 (decision 17); the rules live in PatientService."""
from flask import (Blueprint, abort, flash, make_response, redirect,
                   render_template, request, url_for)
from flask_wtf import FlaskForm
from wtforms import (BooleanField, DateField, SelectChoice, SelectField,
                     StringField)
from wtforms.validators import Optional

from services.access import AccessCheck
from services.patients import DuplicatePatient, PatientError, PatientService

bp = Blueprint("patients", __name__, url_prefix="/patients")
access = AccessCheck()
patients = PatientService()


class PatientForm(FlaskForm):
    # No "required" checks here: PatientService names every wrong field
    # at once (FR-05).
    name = StringField("Name")
    birth_date = DateField("Date of birth", validators=[Optional()])
    phone = StringField("Phone")
    gender = SelectField("Gender (optional)",
                         choices=[SelectChoice("", "Not given"),
                                  SelectChoice("Female", "Female"),
                                  SelectChoice("Male", "Male")])
    address = StringField("Address (optional)")
    save_anyway = BooleanField("Save anyway: this is a different person")


@bp.get("/")
def index():
    """US-05: search by part of the name or the phone (FR-07)."""
    if access.current_role() not in ("Receptionist", "Doctor"):
        abort(403)
    text = request.args.get("q", "")
    found, more = patients.search(text)
    return render_template("patients/index.html", text=text.strip(),
                           found=found, more=more)


@bp.route("/new", methods=["GET", "POST"])
def register():
    """US-04: register a patient and create the portal login (FR-05,
    FR-06)."""
    if access.current_role() != "Receptionist":
        abort(403)
    form = PatientForm()
    errors, duplicates = {}, []
    if form.validate_on_submit():
        try:
            patient, password = patients.register(
                form.name.data, form.birth_date.data, form.phone.data,
                form.gender.data, form.address.data,
                save_anyway=form.save_anyway.data)
        except PatientError as e:
            errors = e.errors
        except DuplicatePatient as e:
            duplicates = e.matches
        else:
            # The welcome slip, shown once (decision 28).
            response = make_response(render_template(
                "patients/welcome_slip.html", patient=patient,
                password=password))
            response.headers["Cache-Control"] = "no-store"
            return response
    elif form.birth_date.errors:
        errors["birth_date"] = "Date of birth: use a real date."
    return render_template("patients/form.html", form=form, errors=errors,
                           duplicates=duplicates, patient=None)


@bp.get("/<int:patient_id>")
def detail(patient_id):
    """US-05: view the personal details (FR-08)."""
    if access.current_role() != "Receptionist":
        abort(403)
    patient = patients.get(patient_id) or abort(404)
    return render_template("patients/detail.html", patient=patient)


@bp.route("/<int:patient_id>/edit", methods=["GET", "POST"])
def edit(patient_id):
    """US-05: edit the personal details (FR-08)."""
    if access.current_role() != "Receptionist":
        abort(403)
    patient = patients.get(patient_id) or abort(404)
    form = PatientForm(data=None if request.method == "POST" else {
        "name": patient.name, "birth_date": patient.birth_date,
        "phone": patient.phone, "gender": patient.gender or "",
        "address": patient.address or ""})
    errors, duplicates = {}, []
    if form.validate_on_submit():
        try:
            patients.update(patient, form.name.data, form.birth_date.data,
                            form.phone.data, form.gender.data,
                            form.address.data,
                            save_anyway=form.save_anyway.data)
        except PatientError as e:
            errors = e.errors
        except DuplicatePatient as e:
            duplicates = e.matches
        else:
            flash("The details are saved.", "success")
            return redirect(url_for("patients.detail",
                                    patient_id=patient.id))
    elif form.birth_date.errors:
        errors["birth_date"] = "Date of birth: use a real date."
    return render_template("patients/form.html", form=form, errors=errors,
                           duplicates=duplicates, patient=patient)
