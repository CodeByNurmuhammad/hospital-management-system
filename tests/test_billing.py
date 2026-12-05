"""US-10 bill and pay (FR-16, FR-17). Increment 0 adds tests for the
Bill model's state methods."""
from datetime import date, datetime

import pytest

from seed_fake_data import add_appointment, add_bill


@pytest.fixture
def bill(db, kim, dr_lee):
    appointment = add_appointment(db, kim, dr_lee,
                                  datetime(2026, 12, 7, 10, 0),
                                  status="Completed")
    return add_bill(db, appointment, 15000)


def test_bill_starts_unpaid(bill):
    assert bill.status == "Unpaid"
    assert bill.paid_date is None


def test_update_amount_while_unpaid(bill):
    bill.update_amount(20000)
    assert bill.amount == 20000


def test_mark_paid_saves_date_and_is_final(bill):
    bill.mark_paid(date(2026, 12, 7))
    assert bill.status == "Paid"
    assert bill.paid_date == date(2026, 12, 7)
    with pytest.raises(ValueError):
        bill.update_amount(1000)
    with pytest.raises(ValueError):
        bill.mark_paid(date(2026, 12, 8))
