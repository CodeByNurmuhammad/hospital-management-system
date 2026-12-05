"""The doctor's today list, patient history and recording a visit
(FR-13 to FR-15). Built in US-08 and US-09.

Until then the doctor's today page is a placeholder, so the US-01 role
tests have a real Doctor page."""
from flask import Blueprint, abort, render_template

from services.access import AccessCheck

bp = Blueprint("consultations", __name__, url_prefix="/consultations")
access = AccessCheck()


@bp.get("/today")
def today():
    if access.current_role() != "Doctor":
        abort(403)
    return render_template("home_placeholder.html", title="Today",
                           story="US-08")
