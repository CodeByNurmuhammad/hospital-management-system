"""Doctor and staff account pages (FR-03, FR-04). Built in US-02, US-03."""
from flask import Blueprint

bp = Blueprint("staff", __name__, url_prefix="/staff")
