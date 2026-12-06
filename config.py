"""Settings for MediCore HMS, read from the .env file.

The same code runs on the developer laptop and on the clinic PC; only
.env differs (documentation Section 6.5). SECRET_KEY lives only in .env
and is never committed (NFR-03).
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def load_env(path=BASE_DIR / ".env"):
    """Copy KEY=value lines from .env into os.environ.

    Values already set in the real environment win. Blank lines and lines
    starting with # are skipped.
    """
    if not Path(path).exists():
        return
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


load_env()


class Config:
    """Normal settings, used by waitress and the flask command."""

    SECRET_KEY = os.environ.get("SECRET_KEY", "")
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", f"sqlite:///{BASE_DIR / 'medicore.db'}")
    # Wait up to 15 s for SQLite's write lock instead of failing at once.
    SQLALCHEMY_ENGINE_OPTIONS = {"connect_args": {"timeout": 15}}
    WTF_CSRF_ENABLED = True
    # Idle logout (FR-01, NFR-03): used from Increment 1.
    STAFF_IDLE_MINUTES = 15
    KIOSK_IDLE_MINUTES = 2


class TestConfig(Config):
    """Settings for pytest: an in-memory database and a fake key."""

    TESTING = True
    SECRET_KEY = "test-only-not-a-secret"
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    # Form tests stay short; the CSRF test (US-01) switches it back on.
    WTF_CSRF_ENABLED = False
