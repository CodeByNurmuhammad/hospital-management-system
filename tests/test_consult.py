"""US-09 history and record visit (FR-14, FR-15). Increment 0 adds tests
for Consultation.add_prescription() and Prescription.is_current()."""
from datetime import date, datetime

import pytest

from seed_fake_data import add_appointment, add_consultation


@pytest.fixture
def visit(db, kim, dr_lee):
    appointment = add_appointment(db, kim, dr_lee,
                                  datetime(2026, 12, 7, 10, 0),
                                  status="Completed")
    return add_consultation(db, appointment, "Common cold", "Rest well")


def test_add_prescription(db, visit):
    line = visit.add_prescription("Paracetamol 500 mg", "1 tablet 3x a day",
                                  5)
    db.session.flush()
    assert visit.prescriptions == [line]
    assert line.consultation_id == visit.id


@pytest.mark.parametrize("today, expected", [
    (date(2026, 12, 6), False),   # before the visit
    (date(2026, 12, 7), True),    # day 1 is the visit day
    (date(2026, 12, 11), True),   # day 5
    (date(2026, 12, 12), False),  # day 6: finished
])
def test_is_current_counts_visit_day_as_day_one(db, visit, today, expected):
    line = visit.add_prescription("Paracetamol 500 mg", "1 tablet", 5)
    db.session.flush()
    assert line.is_current(today) is expected
