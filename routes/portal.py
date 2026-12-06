"""Patient portal, read-only (FR-18, FR-19). Built in US-11.

One page, built from the logged-in patient's own records. The patient
always comes from the session, never from the URL, so no address can
point at another patient's data (FR-19, decision 60). The page has no
forms: the only method is GET. Reads go through PatientService,
ConsultationService, AppointmentService and BillingService."""
from flask import Blueprint, render_template

from services import clock
from services.access import AccessCheck, require_role
from services.billing import BillingService
from services.booking import AppointmentService
from services.consultation import ConsultationService
from services.patients import PatientService

bp = Blueprint("portal", __name__, url_prefix="/portal")


@bp.get("/")
@require_role("Patient")
def index():
    """US-11: my next appointment, current medicines, bills and past
    visits (FR-18)."""
    patient = PatientService().for_user(AccessCheck().current_user())
    now = clock.now_kst()
    if patient is None:  # a Patient login without patient details
        upcoming, medicines, bills, visits = [], [], [], []
    else:
        upcoming = AppointmentService().upcoming(patient, now)
        medicines = ConsultationService().current_prescriptions(
            patient, now.date())
        bills = BillingService().bills_for(patient)
        visits = ConsultationService().history(patient)
    return render_template("portal/index.html", patient=patient,
                           upcoming=upcoming, medicines=medicines,
                           bills=bills, visits=visits)
