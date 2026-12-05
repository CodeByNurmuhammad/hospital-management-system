"""StaffService: doctors and staff accounts (FR-03, FR-04).
Increment 0 adds create_admin() for `flask create-admin`; the rest is
built in US-02 and US-03."""
from models import User

MIN_PASSWORD_LENGTH = 8
MAX_NAME_LENGTH = 50


class StaffError(Exception):
    """A staff account was refused; the message says why."""


class StaffService:
    def __init__(self, db):
        self.db = db

    def create_admin(self, username, name, password):
        """Create an Admin account (FR-04: the first Admin is created with
        `flask create-admin`). The Admin chose the password themselves,
        so no change is forced at first login."""
        username = username.strip()
        name = name.strip()
        if not username or len(username) > MAX_NAME_LENGTH:
            raise StaffError("Username must have 1 to 50 characters")
        if not name or len(name) > MAX_NAME_LENGTH:
            raise StaffError("Name must have 1 to 50 characters")
        if len(password) < MIN_PASSWORD_LENGTH:
            raise StaffError("Password must have at least 8 characters")
        if User.query.filter_by(username=username).first():
            raise StaffError(f"Username {username} already exists")

        admin = User(username=username, name=name, role="Admin")
        admin.set_password(password)  # hashes it, clears the flag
        self.db.session.add(admin)
        self.db.session.commit()
        return admin
