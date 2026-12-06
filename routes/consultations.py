"""The doctor's today list, patient history and recording a visit
(FR-13 to FR-15). US-08 builds the today list; US-09 adds the rest."""
from flask import Blueprint, abort, render_template

from routes.appointments import day_timeline
from services import clock
from services.access import AccessCheck
from services.booking import AppointmentService
from services.staff import StaffService

bp = Blueprint("consultations", __name__, url_prefix="/consultations")
access = AccessCheck()
appointments = AppointmentService()
staff = StaffService()


@bp.get("/today")
def today():
    """US-08: the doctor's own Booked appointments for today, sorted by
    time (FR-13)."""
    if access.current_role() != "Doctor":
        abort(403)
    doctor = staff.doctor_for(access.current_user())
    day = clock.today_kst()
    visits = appointments.todays_list(doctor, day)
    timeline = (day_timeline(day, visits, [doctor]) if doctor is not None
                else None)
    return render_template("consult.html", doctor=doctor, day=day,
                           visits=visits, timeline=timeline, is_today=True)
