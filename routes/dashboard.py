"""Admin dashboard (FR-20). Built in US-12.

Reads through services/billing.py and booking.py. Until US-12 the page is
a placeholder, so the US-01 role tests have a real Admin page."""
from flask import Blueprint, abort, render_template

from services.access import AccessCheck

bp = Blueprint("dashboard", __name__, url_prefix="/dashboard")
access = AccessCheck()


@bp.get("/")
def index():
    if access.current_role() != "Admin":
        abort(403)
    return render_template("home_placeholder.html", title="Dashboard",
                           story="US-12")
