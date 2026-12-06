"""The one place that knows the current time (documentation A9).

The clinic is in Korea, so "now" and "today" are Korean time (KST), a
fixed +09:00 offset; Korea has no daylight saving, so no tzdata package
is needed. Appointment.start is stored as a plain (naive) local KST
datetime, so now_kst() returns a naive datetime too and the two can be
compared directly.

Call it as ``clock.now_kst()`` (not ``from services.clock import
now_kst``) so a test can replace it with monkeypatch. Models never import
this file: their methods take ``today`` as an argument instead.
"""
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9), "KST")


def now_kst():
    """Current Korean date and time, without tzinfo."""
    return datetime.now(KST).replace(tzinfo=None)


def today_kst():
    """Current Korean date."""
    return now_kst().date()
