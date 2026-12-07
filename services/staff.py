"""StaffService: doctors and staff accounts (FR-03, FR-04).

Increment 0 added create_admin() for `flask create-admin`. US-02 adds
add_doctor() and list_doctors(); US-03 adds create_staff(),
list_staff(), get_staff() and deactivate().
"""
import secrets

from models import Doctor, User
from models import db as default_db

MIN_PASSWORD_LENGTH = 8
MAX_NAME_LENGTH = 50
STAFF_ROLES = ("Admin", "Receptionist", "Doctor")
NEW_ACCOUNT_ROLES = ("Receptionist", "Admin")  # doctors: add_doctor()

# Temporary passwords: 10 characters without look-alikes (0/O, 1/l/I),
# so they can be read out or copied from paper without mistakes.
TEMP_PASSWORD_LENGTH = 10
TEMP_PASSWORD_ALPHABET = ("abcdefghijkmnpqrstuvwxyz"
                          "ABCDEFGHJKLMNPQRSTUVWXYZ23456789")


class StaffError(Exception):
    """A doctor or staff account was refused; the message says why."""


def temporary_password():
    """A new random temporary password (FR-03, FR-04, FR-06). Only its
    hash is stored; the user must change it at first login (FR-21)."""
    return "".join(secrets.choice(TEMP_PASSWORD_ALPHABET)
                   for _ in range(TEMP_PASSWORD_LENGTH))


def check_name(value, field="Name"):
    """1 to 50 characters after trimming spaces (FR-03, FR-04)."""
    value = (value or "").strip()
    if not value or len(value) > MAX_NAME_LENGTH:
        raise StaffError(f"{field}: use 1 to {MAX_NAME_LENGTH} characters.")
    return value


class StaffService:
    def __init__(self, db=None):
        # Routes call StaffService() without db: they never import models.
        self.db = db or default_db

    # --- usernames ---------------------------------------------------------

    def check_new_username(self, username):
        """1 to 50 characters, no spaces, not used by any account yet."""
        username = (username or "").strip()
        if not username or len(username) > MAX_NAME_LENGTH:
            raise StaffError(f"Username: use 1 to {MAX_NAME_LENGTH} "
                             f"characters.")
        if any(ch.isspace() for ch in username):
            raise StaffError("Username: no spaces, please.")
        if User.query.filter_by(username=username).first():
            raise StaffError(f"Username: {username} already exists.")
        return username

    # --- the first Admin (FR-04, Increment 0) ------------------------------

    def create_admin(self, username, name, password):
        """Create an Admin account (FR-04: the first Admin is created with
        `flask create-admin`). The Admin chose the password themselves,
        so no change is forced at first login."""
        username = (username or "").strip()
        if not username or len(username) > MAX_NAME_LENGTH:
            raise StaffError(f"Username must have 1 to {MAX_NAME_LENGTH} "
                             f"characters")
        name = (name or "").strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            raise StaffError(f"Name must have 1 to {MAX_NAME_LENGTH} "
                             f"characters")
        if len(password) < MIN_PASSWORD_LENGTH:
            raise StaffError(f"Password must have at least "
                             f"{MIN_PASSWORD_LENGTH} characters")
        if User.query.filter_by(username=username).first():
            raise StaffError(f"Username {username} already exists")

        admin = User(username=username, name=name, role="Admin")
        admin.set_password(password)  # hashes it, clears the flag
        self.db.session.add(admin)
        self.db.session.commit()
        return admin

    # --- doctors (FR-03, US-02) -------------------------------------------

    def add_doctor(self, name, specialty, start_time, end_time, username):
        """Add a doctor and their login in one step (FR-03).

        Checks every rule first, then saves the User and the Doctor in
        one transaction, so a refused form leaves nothing behind.
        Returns (doctor, temporary password); the password is shown to
        the Admin once and only its hash is stored.
        """
        name = check_name(name, "Name")
        specialty = check_name(specialty, "Specialty")
        if start_time is None or end_time is None:
            raise StaffError("Working hours: give a start and an end time.")
        if not start_time < end_time:  # decision 5
            raise StaffError("Working hours: the start time must be before "
                             "the end time.")
        username = self.check_new_username(username)

        password = temporary_password()
        user = User(username=username, name=name, role="Doctor")
        user.set_password(password)
        user.must_change_password = True  # set_password clears it (FR-21)
        doctor = Doctor(user=user, specialty=specialty,
                        start_time=start_time, end_time=end_time)
        self.db.session.add_all([user, doctor])
        self.db.session.commit()
        return doctor, password

    def list_doctors(self):
        """Doctors with an active login, sorted by name: the list the
        booking page offers (US-02, used by US-06)."""
        return (Doctor.query.join(User)
                .filter(User.active.is_(True))
                .order_by(User.name)
                .all())

    def doctor_for(self, user):
        """The Doctor record of a login account, or None (US-08: the
        logged-in doctor's own list)."""
        if user is None:
            return None
        return Doctor.query.filter_by(user_id=user.id).first()

    # --- staff accounts (FR-04, US-03) -------------------------------------

    def create_staff(self, name, username, role):
        """Create a Receptionist or Admin account with a temporary password
        that must be changed at first login (FR-04, FR-21). Returns
        (user, temporary password)."""
        name = check_name(name, "Name")
        if role not in NEW_ACCOUNT_ROLES:
            raise StaffError("Role: choose Receptionist or Admin. Doctors "
                             "are added with the doctor form.")
        username = self.check_new_username(username)
        password = temporary_password()
        user = User(username=username, name=name, role=role)
        user.set_password(password)
        user.must_change_password = True  # set_password clears it (FR-21)
        self.db.session.add(user)
        self.db.session.commit()
        return user, password

    def list_staff(self):
        """Every Admin, Receptionist and Doctor account, active ones first,
        then by role and name."""
        return (User.query.filter(User.role.in_(STAFF_ROLES))
                .order_by(User.active.desc(), User.role, User.name)
                .all())

    def get_staff(self, user_id):
        """A staff account, or None (patients are not staff)."""
        user = self.db.session.get(User, user_id)
        if user is None or user.role not in STAFF_ROLES:
            return None
        return user

    def deactivate(self, user, by):
        """A deactivated account can't log in (FR-04); an open session
        ends at its next request. An Admin can't deactivate their own
        account, so the clinic is never locked out by mistake."""
        if user.id == by.id:
            raise StaffError("You can't deactivate your own account.")
        user.deactivate()
        self.db.session.commit()
