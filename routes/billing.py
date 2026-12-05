"""Bills (FR-16, FR-17). Built in US-10."""
from flask import Blueprint

bp = Blueprint("billing", __name__, url_prefix="/bills")
