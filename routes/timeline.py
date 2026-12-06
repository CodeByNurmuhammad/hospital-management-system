"""The day timeline (DESIGN.md §5), a view helper shared by the
Receptionist's day page (US-07) and the doctor's Today page (US-08).

It only turns appointments that a service already returned into
positions on the page: no rules and no model imports, so no route
imports another route (Refactoring 1)."""
from datetime import datetime, time

from services import clock

HOUR_PX = 96  # 1 hour = 96 px (DESIGN.md §5)


def day_timeline(shown, appointments, doctors):
    """Columns and blocks for the day timeline (DESIGN.md §5), used by
    the day page (US-07) and the doctor's today list (US-08). One column
    per doctor given (plus any doctor with a visit that day); the hours
    run from the earliest doctor start to the latest doctor end
    (decision 47). Cancelled visits are only in the table, so a slot that
    was booked again shows one block."""
    doctors = {d.id: d for d in doctors}
    for a in appointments:
        doctors.setdefault(a.doctor_id, a.doctor)
    if not doctors:
        return None
    columns = sorted(doctors.values(), key=lambda d: d.name)
    first_hour = min(d.start_time.hour for d in columns)
    last_hour = max(d.end_time.hour + (d.end_time.minute > 0)
                    for d in columns)
    top = datetime.combine(shown, time(first_hour))

    def px(moment):
        return round((moment - top).total_seconds() / 3600 * HOUR_PX)

    def at(clock_time):
        return datetime.combine(shown, clock_time)

    return {
        "hours": [(f"{h:02d}:00", (h - first_hour) * HOUR_PX)
                  for h in range(first_hour, last_hour)],
        "height": (last_hour - first_hour) * HOUR_PX,
        "now_px": px(clock.now_kst()),
        "columns": [{
            "doctor": d,
            "off_before": px(at(d.start_time)),
            "off_after": px(at(d.end_time)),
            "blocks": [{"appointment": a, "top": px(a.start),
                        "height": px(a.end) - px(a.start)}
                       for a in appointments
                       if a.doctor_id == d.id and a.status != "Cancelled"],
        } for d in columns],
    }
