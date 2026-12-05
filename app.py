"""MediCore HMS: create_app() builds and starts the Flask app.

Tests call create_app(TestConfig); waitress and the flask command call
create_app() with the normal Config, which reads .env.
"""
from flask import Flask
from flask_wtf import CSRFProtect

from config import Config
from models import db, setup_sqlite
from routes import (appointments, auth, billing, consultations, dashboard,
                    patients, portal, staff)

csrf = CSRFProtect()

BLUEPRINTS = (auth.bp, patients.bp, staff.bp, appointments.bp,
              consultations.bp, billing.bp, portal.bp, dashboard.bp)


def create_app(config=Config):
    app = Flask(__name__)
    app.config.from_object(config)
    if not app.config.get("SECRET_KEY"):
        raise RuntimeError(
            "SECRET_KEY is missing. Copy .env.example to .env and set it.")

    csrf.init_app(app)  # a CSRF token on every form (NFR-03)
    db.init_app(app)
    for blueprint in BLUEPRINTS:
        app.register_blueprint(blueprint)

    with app.app_context():
        setup_sqlite(db.engine)
        db.create_all()
    return app
