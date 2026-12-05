"""User: one login account with exactly one role (FR-02).

The person's name is stored here only; Doctor and Patient read it from
their linked User (Figure 4.4).
"""
from werkzeug.security import check_password_hash, generate_password_hash

from models import db

ROLES = ("Admin", "Receptionist", "Doctor", "Patient")


class User(db.Model):
    __tablename__ = "users"
    __table_args__ = (
        db.CheckConstraint("length(name) BETWEEN 1 AND 50",
                           name="ck_user_name_length"),
        db.CheckConstraint(
            "role IN ('Admin', 'Receptionist', 'Doctor', 'Patient')",
            name="ck_user_role"),
    )

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    name = db.Column(db.String(50), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)
    active = db.Column(db.Boolean, nullable=False, default=True)
    must_change_password = db.Column(db.Boolean, nullable=False,
                                     default=True)

    def check_password(self, password):
        """True if password matches the stored hash."""
        return check_password_hash(self.password_hash, password)

    def set_password(self, new):
        """Store only the hash of new (NFR-03) and clear the first-login
        flag (FR-21)."""
        self.password_hash = generate_password_hash(new)
        self.must_change_password = False

    def deactivate(self):
        """A deactivated account can't log in (FR-04)."""
        self.active = False

    def __repr__(self):
        return f"<User {self.username} ({self.role})>"
