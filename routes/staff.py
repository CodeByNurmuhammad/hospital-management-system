"""Doctor and staff account pages (FR-03, FR-04). Built in US-02 and
US-03. Admin only: every route checks the role itself until
Refactoring 2 (decision 17); the rules live in StaffService."""
from flask import (Blueprint, abort, flash, make_response, redirect,
                   render_template, url_for)
from flask_wtf import FlaskForm
from wtforms import SelectChoice, SelectField, StringField, TimeField
from wtforms.validators import DataRequired

from services.access import AccessCheck
from services.staff import StaffError, StaffService

bp = Blueprint("staff", __name__, url_prefix="/staff")
access = AccessCheck()
staff = StaffService()

# Which form field a StaffError belongs to, from the start of its message
# ("Name: use 1 to 50 characters.").
ERROR_FIELDS = {"Name": "name", "Specialty": "specialty",
                "Working hours": "end_time", "Username": "username",
                "Role": "role"}


def field_errors(message):
    return {ERROR_FIELDS.get(message.split(":", 1)[0], "name"): message}


class DoctorForm(FlaskForm):
    name = StringField("Name", validators=[DataRequired()])
    specialty = StringField("Specialty", validators=[DataRequired()])
    start_time = TimeField("Start time", validators=[DataRequired()])
    end_time = TimeField("End time", validators=[DataRequired()])
    username = StringField("Username", validators=[DataRequired()])


@bp.get("/doctors")
def doctors():
    if access.current_role() != "Admin":
        abort(403)
    return render_template("staff/doctors.html",
                           doctors=staff.list_doctors())


@bp.route("/doctors/new", methods=["GET", "POST"])
def add_doctor():
    """FR-03: the doctor and their login in one form."""
    if access.current_role() != "Admin":
        abort(403)
    form = DoctorForm()
    errors = {}
    if form.validate_on_submit():
        try:
            doctor, password = staff.add_doctor(
                form.name.data, form.specialty.data, form.start_time.data,
                form.end_time.data, form.username.data)
        except StaffError as e:
            errors = field_errors(str(e))
        else:
            # Shown once, straight from this POST: never in a redirect or
            # a flash message, which would put it in the session cookie.
            response = make_response(render_template(
                "staff/doctor_created.html", doctor=doctor,
                password=password))
            response.headers["Cache-Control"] = "no-store"
            return response
    return render_template("staff/doctor_form.html", form=form,
                           errors=errors)


class StaffForm(FlaskForm):
    name = StringField("Name", validators=[DataRequired()])
    username = StringField("Username", validators=[DataRequired()])
    role = SelectField("Role", choices=[
        SelectChoice("Receptionist", "Receptionist"),
        SelectChoice("Admin", "Admin")], validate_choice=False)


@bp.get("/accounts")
def accounts():
    """US-03: every staff account, with Deactivate (FR-04)."""
    if access.current_role() != "Admin":
        abort(403)
    return render_template("staff/accounts.html", accounts=staff.list_staff())


@bp.route("/accounts/new", methods=["GET", "POST"])
def add_account():
    """US-03: a Receptionist or Admin account with a temporary password."""
    if access.current_role() != "Admin":
        abort(403)
    form = StaffForm()
    errors = {}
    if form.validate_on_submit():
        try:
            user, password = staff.create_staff(
                form.name.data, form.username.data, form.role.data)
        except StaffError as e:
            errors = field_errors(str(e))
        else:
            response = make_response(render_template(
                "staff/account_created.html", user=user, password=password))
            response.headers["Cache-Control"] = "no-store"  # decision 28
            return response
    return render_template("staff/account_form.html", form=form,
                           errors=errors)


@bp.post("/accounts/<int:user_id>/deactivate")
def deactivate(user_id):
    """US-03: a deactivated account can't log in (FR-04)."""
    if access.current_role() != "Admin":
        abort(403)
    user = staff.get_staff(user_id) or abort(404)
    try:
        staff.deactivate(user, by=access.current_user())
    except StaffError as e:
        flash(str(e), "error")
    else:
        flash(f"{user.name} is deactivated and can no longer sign in.",
              "success")
    return redirect(url_for("staff.accounts"))


@bp.get("/")
def index():
    if access.current_role() != "Admin":
        abort(403)
    return redirect(url_for("staff.doctors"))
