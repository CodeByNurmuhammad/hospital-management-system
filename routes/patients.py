"""Patient pages (FR-05 to FR-08). Built in US-04 and US-05.

Until US-04 the list page is a placeholder, so the US-01 role tests have
a real Receptionist page."""
from flask import Blueprint, abort, render_template

from services.access import AccessCheck

bp = Blueprint("patients", __name__, url_prefix="/patients")
access = AccessCheck()


@bp.get("/")
def index():
    if access.current_role() != "Receptionist":
        abort(403)
    return render_template("home_placeholder.html", title="Patients",
                           story="US-04")
