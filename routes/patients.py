"""Patient pages (FR-05 to FR-08). Built in US-04 and US-05."""
from flask import Blueprint

bp = Blueprint("patients", __name__, url_prefix="/patients")
