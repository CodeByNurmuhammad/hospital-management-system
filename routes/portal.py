"""Patient portal, read-only (FR-18, FR-19). Built in US-11.

Reads through services/patients.py, booking.py and billing.py."""
from flask import Blueprint

bp = Blueprint("portal", __name__, url_prefix="/portal")
