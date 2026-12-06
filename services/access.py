"""AccessCheck: log in, log out, who is logged in, and the checks that
run before every request (FR-01, FR-02, FR-21, NFR-03).

The session (a signed cookie, so it can't be changed in the browser)
holds three things: the user's id, their role and the time of their last
request ("last_seen", KST). Every "now" comes from clock.now_kst(), so
the idle-logout tests can move the clock.

Role checks: every route names its role with the @require_role
decorator below, e.g. ``@require_role("Admin")``; any other role gets
HTTP 403 (FR-02, NFR-04). Refactoring 2 (Section 8.1, Figure 8.5)
replaced the role check that each route used to copy.
"""
from datetime import datetime, timedelta
from functools import wraps

from flask import (abort, current_app, flash, redirect, request, session,
                   url_for)

from models import User, db
from services import clock
from services.staff import MIN_PASSWORD_LENGTH

# The one message for every failed login, so the page never tells
# whether the username exists or the account was deactivated.
LOGIN_ERROR = "Username or password is wrong."

# Each role's own first page.
HOME_ENDPOINTS = {
    "Admin": "dashboard.index",
    "Receptionist": "patients.index",
    "Doctor": "consultations.today",
    "Patient": "portal.index",
}

# Pages anyone may open without logging in.
OPEN_ENDPOINTS = {"auth.login", "static"}

# The only pages a user with a temporary password may open (FR-21).
PASSWORD_CHANGE_ENDPOINTS = {"auth.change_password", "auth.logout"}


# The four roles of the permission matrix (Section 3.2).
ROLES = ("Admin", "Receptionist", "Doctor", "Patient")


def require_role(*roles):
    """Decorator: the route may only be used by these roles; any other
    logged-in role gets HTTP 403 (FR-02). Put it under @bp.get/@bp.route:

        @bp.get("/today")
        @require_role("Doctor")
        def today(): ...

    Logging in is checked before every request (check_request), so the
    decorator only compares the role. A role name that doesn't exist is
    a programming mistake and fails when the app starts.
    """
    unknown = [role for role in roles if role not in ROLES]
    if not roles or unknown:
        raise ValueError(f"require_role needs roles from {ROLES}, "
                         f"got {roles}")

    def decorator(view):
        @wraps(view)
        def checked(*args, **kwargs):
            if AccessCheck().current_role() not in roles:
                abort(403)
            return view(*args, **kwargs)
        return checked
    return decorator


class AccessError(Exception):
    """A login or password change was refused; the message says why."""


class AccessCheck:
    # --- log in / log out -------------------------------------------------

    def login(self, username, password):
        """Start a session for a valid, active account (FR-01).

        Wrong password, unknown username and deactivated account all
        raise the same AccessError (FR-04, Section 7.2).
        """
        user = User.query.filter_by(username=(username or "").strip()).first()
        if user is None or not user.active or not user.check_password(
                password or ""):
            raise AccessError(LOGIN_ERROR)
        session.clear()  # nothing from an earlier visitor survives
        session["user_id"] = user.id
        session["role"] = user.role
        self._touch()
        return user

    def logout(self):
        """End the session (FR-01)."""
        session.clear()

    # --- who is logged in -------------------------------------------------

    def current_user(self):
        """The logged-in User, or None."""
        user_id = session.get("user_id")
        if user_id is None:
            return None
        return db.session.get(User, user_id)

    def current_role(self):
        """'Admin', 'Receptionist', 'Doctor', 'Patient', or None."""
        return session.get("role")

    def home_url(self, role=None):
        """The first page of a role (the login page if there is none)."""
        endpoint = HOME_ENDPOINTS.get(role or self.current_role())
        return url_for(endpoint or "auth.login")

    def idle_limit(self, role):
        """How long a session may stay idle: 2 minutes at the patient
        kiosk, 15 minutes for staff (FR-01, NFR-03)."""
        config = current_app.config
        minutes = (config["KIOSK_IDLE_MINUTES"] if role == "Patient"
                   else config["STAFF_IDLE_MINUTES"])
        return timedelta(minutes=minutes)

    # --- change password (FR-21) -----------------------------------------

    def change_password(self, user, current, new, confirm):
        """Check the rules, then store only the hash of the new password
        and clear the first-login flag."""
        if not user.check_password(current or ""):
            raise AccessError("Current password: this is not your current "
                              "password.")
        if len(new or "") < MIN_PASSWORD_LENGTH:
            raise AccessError(f"New password: use at least "
                              f"{MIN_PASSWORD_LENGTH} characters.")
        if new != confirm:
            raise AccessError("Confirm password: the two new passwords are "
                              "not the same.")
        if new == current:
            raise AccessError("New password: choose a password different "
                              "from the current one.")
        user.set_password(new)
        db.session.commit()

    # --- the checks before every request ---------------------------------

    def check_request(self):
        """Run before every request (registered by create_app).

        Returns a redirect when the request may not go on, or None.
        In order: logged in? still active? idle too long? must the
        password still be changed? Then the idle clock restarts.
        """
        if request.endpoint in OPEN_ENDPOINTS:
            return None

        user = self.current_user()
        if user is None or not user.active:
            self.logout()
            return redirect(url_for("auth.login"))

        if self._idle_too_long(user.role):
            self.logout()
            flash("You were signed out because the screen was not used "
                  "for a while. Please sign in again.", "info")
            return redirect(url_for("auth.login"))

        if (user.must_change_password
                and request.endpoint not in PASSWORD_CHANGE_ENDPOINTS):
            return redirect(url_for("auth.change_password"))

        self._touch()
        return None

    def add_no_store(self, response):
        """Shared kiosk: portal pages must not stay in the browser's
        cache or history (decision 8)."""
        if request.blueprint == "portal" or self.current_role() == "Patient":
            response.headers["Cache-Control"] = "no-store"
        return response

    # --- helpers ----------------------------------------------------------

    def _touch(self):
        session["last_seen"] = clock.now_kst().isoformat()

    def _idle_too_long(self, role):
        last_seen = session.get("last_seen")
        if last_seen is None:
            return True
        idle = clock.now_kst() - datetime.fromisoformat(last_seen)
        return idle >= self.idle_limit(role)
