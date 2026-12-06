"""Patient portal, read-only (FR-18, FR-19). Built in US-11.

Reads through services/patients.py, booking.py and billing.py. Until
US-11 the start page is a placeholder, so the US-01 role tests have a
real Patient page."""
from flask import Blueprint, abort, render_template

from services.access import AccessCheck

bp = Blueprint("portal", __name__, url_prefix="/portal")
access = AccessCheck()


@bp.get("/")
def index():
    if access.current_role() != "Patient":
        abort(403)
    return render_template("portal/index.html")
