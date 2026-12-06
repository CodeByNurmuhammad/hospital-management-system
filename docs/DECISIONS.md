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

## Added in Increment 1 (US-01)

17. **Role checks:** every page route names its role with
    `@require_role("Admin")` from `services/access.py`; any other role
    gets HTTP 403. In Increments 1 to 3 each route copied its own check
    (`if access.current_role() != "Admin": abort(403)`); Refactoring 2
    replaced the copies in its own commit (Section 8.1, Figure 8.5).
18. **Placeholder first pages** sit in the blueprint that will own the real
    page, so later stories replace them in place: `/dashboard/` (Admin,
    US-12), `/patients/` (Receptionist, US-04), `/consultations/today`
    (Doctor, US-08), `/portal/` (Patient, US-11).
19. **Idle logout:** "idle" is the time since the last page request,
    measured with `clock.now_kst()`. The Patient role is the kiosk: its
    session ends at 2 minutes or more, staff sessions at 15 minutes or
    more. The kiosk's "Signs out in m:ss" chip counts from page load, the
    same clock the server uses.
20. **One login error:** a wrong password, an unknown username and a
    deactivated account all show "Username or password is wrong." An
    account deactivated during a session is signed out at its next request.
21. **Logout is a POST form** with a CSRF token, so another site can't
    sign a user out.
22. **Change password** asks for the current password, the new one (at
    least 8 characters) and the new one again; the new password must differ
    from the current one.
23. **Login field label:** "Patient number or username", because staff use
    the same page as the kiosk.
24. **Pretendard subset files:** the `woff2-subset` files (Latin and the
    2,350 common Hangul syllables) in 4 weights, about 1 MB in all instead
    of about 3 MB.
25. **New password must differ from the current one.** FR-21 does not ask
    for this; we keep it as a small extra safety rule, because a forced
    change that allows the same temporary password back would change
    nothing. `AccessCheck.change_password` refuses it with "New password:
    choose a password different from the current one."

## Added in Increment 2

26. **Doctor username:** the Admin types it in the add-doctor form (1 to
    50 characters, no spaces, unique), like `flask create-admin`.
27. **Temporary passwords** (doctors, staff, patients) are 10 random
    characters from Python's `secrets` module, without look-alikes
    (0/O, 1/l/I). Only the hash is stored.
28. **Shown once:** the temporary password appears only on the page that
    answers the form POST, with `Cache-Control: no-store`. It is never put
    in a redirect or a flash message, because Flask's session cookie is
    signed but not encrypted. Posting the form again is refused because
    the username already exists.
29. **"Appears in the booking list" (US-02):** until the booking page is
    built (US-06), the booking list is `StaffService.list_doctors()`
    (active doctors, sorted by name), also shown on the Admin's Doctors
    page. US-06 fills the booking form's doctor list from it.
30. **Working hours:** only "start before end" is checked (decision 5);
    there is no extra limit to clinic opening hours.
31. **Duplicate patient (decision 6 in detail):** a duplicate is a patient
    with exactly the same name, date of birth and phone (after trimming
    spaces). The form then shows the matching patient numbers and a
    "Save anyway" checkbox; nothing is saved until it is ticked.
32. **Patient form errors:** PatientService checks every field and names
    each wrong one at once ("Phone: use the form 010-XXXX-XXXX.").
    Gender is optional (Female, Male or not given); the address is
    optional, at most 200 characters. A birth date of today is allowed.
33. **Patient numbers** are counted up from the highest one (P00001,
    P00002, ...) inside the same write transaction as the save
    (BEGIN IMMEDIATE), so two receptionists can't get the same number;
    the unique column is the second guard.
34. **Welcome slip:** the answer to the registration POST is the printable
    A6 slip (decision 28: shown once, no-store). The browser prints it;
    print CSS hides the app frame.
35. **Who may do what with patients (Section 3.2):** search is open to
    the Receptionist and the Doctor (FR-07); viewing and editing the
    personal details is Receptionist only (FR-08). The Doctor's list has
    no details link; from US-09 it links to the patient's history.
36. **Search (FR-07):** the text is matched anywhere in the name (any
    case) or the phone; a phone typed without dashes also matches. % and
    _ match themselves. Results are sorted by name, the first 50 are shown
    (decision 7) with a note when there are more. An empty search lists
    nobody.
37. **Editing (FR-08)** uses the same field rules and duplicate warning
    as registering (decisions 31, 32), ignoring the patient being edited.
    The patient number and the portal login never change.
38. **Staff accounts (FR-04):** the Admin creates Receptionist and Admin
    accounts on the Staff accounts page; doctors are created with the
    doctor form (US-02), which also takes their hours. Every new account
    gets a temporary password (decisions 27, 28).
39. **Deactivate:** works for any Admin, Receptionist or Doctor account
    (a deactivated doctor leaves the booking list), but never for the
    Admin's own account, so the clinic can't be locked out by mistake.
    Patients are not staff and can't be deactivated here. There is no
    "reactivate" in v1.0: FR-04 doesn't ask for it.

## Added in Increment 3

40. **Booking form (US-06):** the Receptionist types the patient number
    (small letters and spaces are allowed), picks a doctor from the
    booking list (decision 29: active doctors only), a date, a start time
    (any minute) and a length of 30, 45 or 60 minutes. The patient page
    has a "Book appointment" button that fills in the patient number.
41. **Order of the booking checks and their reasons** (Figure 4.3): first
    the date ("Time is in the past", "Closed on Saturday and Sunday",
    "More than 60 days ahead"), then the doctor's hours ("Outside working
    hours", with the doctor's hours), then the doctor overlap ("Doctor
    already booked") and the patient overlap ("Patient already booked").
    The first rule that fails is shown at the top of the form, and
    nothing is saved.
42. **After a booking** the day page of the booked date opens (US-07),
    with the message "Booked: <patient> with <doctor>, <day>,
    <start>–<end>.", so the new visit is visible on the timeline.
43. **Booking tests go through the page** (Flask test client as a
    Receptionist), so test_booking.py stays the same when the rules move
    into AppointmentService (Refactoring 1). After that refactoring a
    component test of `AppointmentService.check_date()` is added.
44. **Red, then green:** each US-06 test was committed alone before its
    code. test_accepts_back_to_back, test_accepts_other_doctor_same_time
    and test_concurrent_overlapping_bookings were already green on their
    first run (the code of an earlier test already covered them); their
    commits say so. With the BEGIN IMMEDIATE listener switched off,
    test_concurrent_overlapping_bookings fails (both bookings saved).
    The past-time and working-hours rules of FR-11, which none of the 7
    tests covers, got their own red and green pair.
45. *(Removed at the end of Increment 3. It allowed
    `routes/appointments.py` to import models until Refactoring 1; the
    number stays so that 46 to 55 keep theirs.)*
46. **Cancelling (US-07, FR-12):** the Receptionist opens the day page,
    clicks "Cancel" on a Booked visit, and confirms on a page of its own
    with the red "Cancel appointment" button (the only Danger button,
    DESIGN.md §5; no browser pop-up). A past Booked visit (a no-show) can
    be cancelled too. A Completed or Cancelled visit can't: the page says
    "This appointment is <status> and can't be cancelled." (A6).
47. **Day timeline range:** DESIGN.md says 09:00–17:00, but a doctor may
    work later (the demo's Dr. Han works 10:00–18:00). The timeline runs
    from the earliest doctor start to the latest doctor end of that day's
    columns, 96 px an hour; hours a doctor doesn't work are shaded. There
    is one column per active doctor, plus any doctor with a visit that
    day. Cancelled visits are only in the table, so a slot booked again
    shows one block. The copper "now" line shows on today's page.
48. **Day page:** Receptionist only, at `/appointments/`. It opens on
    today; `?date=2026-12-11` opens another day, and a wrong date opens
    today. Previous-day and next-day links move one calendar day.
49. **`AppointmentService.todays_list(doctor, today)`** is written in the
    service from the start (US-08), as Section 6.1 names it. It only reads;
    the booking and cancel rules that Refactoring 1 moves are the ones of
    US-06 and US-07.
50. **The doctor's Today page (US-08, FR-13):** the logged-in doctor's
    own Booked visits of today, sorted by time, as a one-column timeline
    and a table. A visit whose time has passed stays on the list while it
    is Booked (the doctor may still record it, or the Receptionist cancels
    a no-show). An empty list says "No more appointments today." A Doctor
    login without a Doctor record (only made in tests) sees an empty list.
51. **One timeline for two pages:** `templates/_timeline.html` and
    `day_timeline(day, appointments, doctors)` are shared by the day page
    (all active doctors) and the Today page (the doctor alone).
52. **`ConsultationService` holds the FR-15 rules from the start** (US-09),
    as the handoff names `record_visit(doctor, appointment, today)`;
    Refactoring 1 is only about the booking and cancel rules.
    `routes/consultations.py` never imports models.
53. **Who may record a visit (FR-15, A6):** another doctor's appointment
    answers HTTP 403, because the permission matrix allows recording only
    for the doctor's own appointments; the service refuses it too, as a
    second guard. Another date ("A visit is recorded on its own date
    (...)") and a Completed or Cancelled appointment ("This appointment is
    <status> and can't be recorded.") send the doctor back to Today with
    the reason. A visit may be recorded at any time on its date.
54. **The record-visit form:** diagnosis is required (1 to 1,000
    characters), notes are optional (at most 2,000). There are 5
    prescription rows (medicine, dose, days); empty rows are skipped, so a
    visit may have no prescription. In a used row every field is needed:
    medicine and dose at most 100 characters (the column sizes), days a
    whole number from 1 to 365. Every wrong field is named at once. The
    consultation, its prescriptions and the Completed status are saved in
    one transaction.
55. **History page (FR-14):** Doctor only, for any patient, newest first
    (by appointment start). Each consultation shows date and time, doctor,
    diagnosis, notes and prescription lines. It opens from the Today list
    and from the Doctor's patient search. Besides `consult.html` (the Today
    page), the consultation pages are `history.html` and
    `record_visit.html`, like `appointments_day.html` and
    `cancel_confirm.html` next to `booking.html`.
56. **Layering test (NFR-07), on from the end of Increment 3:**
    `test_no_file_in_routes_imports_from_models` (in `test_auth.py`, with
    the role tests) reads every file in `routes/` and fails on any import
    of `models`, also inside a function. CI runs it on every push. Routes
    reach data only through services; `routes/timeline.py` is a view
    helper without model imports, so no route imports another route.
    The login, logout, change-password and home routes have no
    `@require_role`: they are for any logged-in user (login for anyone),
    and they keep their own "not logged in -> login page" check.

## Added in Increment 4

57. **Billing (US-10, FR-16, FR-17):** the rules live in `BillingService`.
    A Completed row on the Receptionist's day page links to "Create bill",
    or to its bill with the status pill. Only a Completed appointment can
    be billed. Opening "Create bill" for an appointment that already has
    one goes to that bill; the service also refuses a second bill, and
    the unique `appointment_id` column is the last guard.
58. **The amount (A3):** whole won, typed as digits with or without
    thousands commas (`45000` or `45,000`), from 1 to 10,000,000. Spaces
    inside, decimals, signs, `₩` or wrongly placed commas are refused with
    "Amount: use a whole number of won from 1 to 10,000,000." Amounts are
    shown as "45,000 KRW".
59. **Mark paid** saves `clock.today_kst()` as the payment date (decision
    16). It is one button without a confirmation page, because it is the
    normal end of checkout; the Danger button stays reserved for
    cancelling (DESIGN.md §5). A Paid bill shows no forms ("This bill is
    Paid and final."); trying anyway gives "A Paid bill can't be changed."
    or "This bill is already Paid." (A6).
60. **Portal and FR-19:** the portal is one read-only page at `/portal/`.
    It takes the patient from the session (`PatientService.for_user`),
    never from the URL, so no address can point at another patient;
    query strings are ignored. Every staff URL that carries a patient,
    appointment or bill ID answers 403 to a Patient (`@require_role`), and
    the portal itself accepts only GET (any other method gives 405). It
    shows Booked appointments from now on (the first one in the navy
    band), medicines still running today with "Day n of m" (decision 3),
    bills with their pills, and past visits newest first. A Patient
    login without patient details sees the empty page.
61. **Portal photo:** none for now (the user's choice). The photo slot is
    a plain navy panel, so the page looks finished; the photo is chosen
    from Unsplash at the end of the project and set as that panel's
    background. Nothing was downloaded.
62. **Dashboard count (US-12, FR-20):** "today's appointments" means
    every appointment of today except Cancelled ones, so Booked and
    Completed both count (`AppointmentService.clinic_day`). This differs
    on purpose from the doctor's today list (decision 1: Booked only):
    the doctor needs the visits still to come, while the Admin needs the
    clinic's whole day. "Unpaid bills" counts every Unpaid bill, whatever
    its date (`BillingService.unpaid_count`).
63. **No patient names on the dashboard:** the permission matrix gives the
    Admin no patient details, so the table shows time, doctor, length
    and status only. `home_placeholder.html` was removed: no page uses it
    any more.
64. **Date picker on the day page (US-07, FR-12, post-v1.0):** besides
    Previous day and Next day, the Receptionist can jump to any date. It
    is a plain GET form to `/appointments/?date=...` with the browser's
    own calendar (`<input type="date">`), so no JavaScript is needed and
    the route did not change. An invalid date falls back to today
    (`day_from`). A Today button appears when another day is shown.
