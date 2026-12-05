"""Patient pages (FR-05 to FR-08). Built in US-04 and US-05.

Register is Receptionist only. Every route checks the role itself until
Refactoring 2 (decision 17); the rules live in PatientService."""
from flask import Blueprint, abort, make_response, render_template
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
    if access.current_role() != "Receptionist":
        abort(403)
    return render_template("patients/index.html")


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
                           duplicates=duplicates)
