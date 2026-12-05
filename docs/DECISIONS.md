# Design decisions

Decisions where the documentation left a choice open. Each one is
followed everywhere in the code and the tests.

## Rules

1. **Today's list** (`todays_list()`) shows Booked appointments only.
2. **"More than 60 days ahead"** counts calendar dates.
3. **Prescription days:** day 1 is the visit day. 5 days from 7 Dec means
   up to and including 11 Dec.
4. **Time:** one `now_kst()` helper with a fixed +09:00 offset (no tzdata
   package). All "now" and "today" go through it, so tests can replace it.
5. **Working hours:** a doctor's start time must be before the end time.
6. **Duplicate patient:** a warning plus a "Save anyway" checkbox.
7. **Patient search** shows the first 50 results.
8. **Kiosk:** logs out in the browser after 2 minutes of no activity, and
   portal pages send `Cache-Control: no-store`.
9. **Concurrency test:** `test_concurrent_overlapping_bookings` uses a
   temporary database FILE, not `:memory:`.

## Added in Increment 0

10. **`services/clock.py`** holds `now_kst()` and `today_kst()`. It is one
    file more than Appendix F. `now_kst()` returns a plain (naive) KST
    datetime, the same form as `Appointment.start`. Code calls it as
    `clock.now_kst()` so tests can replace it. Models never import it:
    model methods that need the date take `today` as an argument.
11. **The 5,000-patient seed reuses one temporary-password hash** for
    speed (hashing 5,000 times would take minutes). This is fake data
    only, and every seeded account must still change its password at
    first login.
12. **`flask create-admin`** sets `must_change_password = False`, because
    the Admin chose the password themselves.
13. **Wrong state moves** (such as cancelling a Completed appointment or
    editing a Paid bill) raise `ValueError` with a message (A6).
14. **CSRF in tests:** CSRF is on in the app. `TestConfig` turns it off so
    form tests stay short. A dedicated test in US-01 turns it back on and
    checks that a form posted without a token is refused.
15. **`setup.cfg`** holds the flake8 and pytest settings (tool settings
    only, not part of the app).
16. **`Bill.mark_paid(today)`** takes today's date as an argument, although
    the class diagram (Figure 4.4) shows `mark_paid()`. It follows the rule
    that model methods needing the date take `today`, so the payment date
    comes from `clock.today_kst()` in the service and tests can fix it.
