"""Admin dashboard (FR-20). Built in US-12.

Today's appointments and the number of unpaid bills. Reads through
AppointmentService and BillingService only. Patient names are left out:
the permission matrix gives the Admin no patient details (decision
63)."""
from flask import Blueprint, render_template

from services import clock
from services.access import require_role
from services.billing import BillingService
from services.booking import AppointmentService

bp = Blueprint("dashboard", __name__, url_prefix="/dashboard")


@bp.get("/")
@require_role("Admin")
def index():
    """US-12: today's appointments (all but Cancelled) and the unpaid
    bills."""
    today = clock.today_kst()
    return render_template("dashboard.html", today=today,
                           appointments=AppointmentService().clinic_day(
                               today),
                           unpaid=BillingService().unpaid_count())
