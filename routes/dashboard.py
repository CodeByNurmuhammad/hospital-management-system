"""Admin dashboard (FR-20). Built in US-12.

Reads through services/billing.py and booking.py."""
from flask import Blueprint

bp = Blueprint("dashboard", __name__, url_prefix="/dashboard")
