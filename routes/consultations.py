"""Patient history and recording a visit (FR-14, FR-15). Built in US-09."""
from flask import Blueprint

bp = Blueprint("consultations", __name__, url_prefix="/consultations")
