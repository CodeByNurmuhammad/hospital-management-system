"""MediCore HMS: create_app() builds and starts the Flask app.

Tests call create_app(TestConfig); waitress and the flask command call
create_app() with the normal Config, which reads .env.
"""
import click
from flask import Flask, render_template
from flask_wtf import CSRFProtect

from config import Config
from models import db, setup_sqlite
from routes import (appointments, auth, billing, consultations, dashboard,
                    patients, portal, staff)
from services import clock
from services.access import AccessCheck
from services.staff import StaffError, StaffService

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
    register_access(app)

    app.cli.add_command(create_admin_command)

    with app.app_context():
        setup_sqlite(db.engine)
        db.create_all()
    return app


def register_access(app):
    """Login, idle logout and forced password change before every request
    (FR-01, FR-21), the 403 and 404 pages (FR-02) and no-store on portal
    pages."""
    access = AccessCheck()
    app.before_request(access.check_request)
    app.after_request(access.add_no_store)

    @app.errorhandler(403)
    def access_denied(error):
        return render_template("403.html"), 403

    @app.errorhandler(404)
    def not_found(error):
        return render_template("404.html"), 404

    @app.context_processor
    def page_globals():
        # What every page frame shows: who is logged in and the KST time.
        return {"current_user": access.current_user(),
                "home_url": access.home_url,
                "now_kst": clock.now_kst()}


@click.command("create-admin")
def create_admin_command():
    """Create the first Admin account (FR-04)."""
    username = click.prompt("Username")
    name = click.prompt("Name")
    password = click.prompt("Password (at least 8 characters)",
                            hide_input=True, confirmation_prompt=True)
    try:
        StaffService(db).create_admin(username, name, password)
    except StaffError as error:
        raise click.ClickException(str(error))
    click.echo(f"Admin account {username.strip()} created.")
