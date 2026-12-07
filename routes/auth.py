"""Login, logout and change password (FR-01, FR-21).

The routes only connect the pages to AccessCheck; the rules (one general
login error, at least 8 characters, ...) live in services/access.py.
"""
from flask import Blueprint, flash, redirect, render_template, url_for
from flask_wtf import FlaskForm
from wtforms import PasswordField, StringField
from wtforms.validators import DataRequired

from services.access import AccessCheck, AccessError

bp = Blueprint("auth", __name__)
access = AccessCheck()


class LoginForm(FlaskForm):
    username = StringField("Patient number or username",
                           validators=[DataRequired()])
    password = PasswordField("Password", validators=[DataRequired()])


class ChangePasswordForm(FlaskForm):
    current_password = PasswordField("Current password",
                                     validators=[DataRequired()])
    new_password = PasswordField("New password", validators=[DataRequired()])
    confirm_password = PasswordField("Confirm new password",
                                     validators=[DataRequired()])


@bp.route("/login", methods=["GET", "POST"])
def login():
    """Open to everyone: the only page that needs no login (FR-01)."""
    if access.current_user() is not None:
        return redirect(access.home_url())
    form = LoginForm()
    error = None
    if form.validate_on_submit():
        try:
            access.login(form.username.data, form.password.data)
        except AccessError as e:
            error = str(e)
        else:
            return redirect(access.home_url())
    return render_template("login.html", form=form, error=error)


@bp.post("/logout")
def logout():
    """Every role (FR-01). A POST form with a CSRF token, so another site
    can't sign a user out."""
    access.logout()
    flash("You are signed out.", "success")
    return redirect(url_for("auth.login"))


@bp.route("/change-password", methods=["GET", "POST"])
def change_password():
    """Every role may change their own password (FR-21). A user with a
    temporary password is sent here before any other page."""
    user = access.current_user()
    # No @require_role (every role), so the route checks login itself.
    if user is None:
        return redirect(url_for("auth.login"))
    form = ChangePasswordForm()
    error = None
    if form.validate_on_submit():
        try:
            access.change_password(user, form.current_password.data,
                                   form.new_password.data,
                                   form.confirm_password.data)
        except AccessError as e:
            error = str(e)
        else:
            flash("Your password is changed.", "success")
            return redirect(access.home_url())
    return render_template("change_password.html", form=form, error=error,
                           forced=user.must_change_password)


@bp.get("/")
def home():
    """The address of the server sends each role to its own first page."""
    return redirect(access.home_url())
