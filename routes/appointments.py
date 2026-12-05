"""Booking, cancelling and today's list (FR-09 to FR-13). US-06 to US-08."""
from flask import Blueprint

bp = Blueprint("appointments", __name__, url_prefix="/appointments")
