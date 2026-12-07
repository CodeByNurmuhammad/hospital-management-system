"""US-10 bill and pay (FR-16, FR-17). Increment 0 adds tests for the
Bill model's state methods."""
from datetime import date, datetime

import pytest

from models import Bill
from services import clock
from services.billing import BillingError, BillingService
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


# --- US-10: bill a finished visit and mark it paid ----------------------
#
# "Now" is fixed at Monday 7 Dec 2026, 11:00 KST, after Kim's visit.

NOW = datetime(2026, 12, 7, 11, 0)


@pytest.fixture
def desk(monkeypatch, sign_in):
    # Clock first, then log in (or the idle logout ends the session).
    monkeypatch.setattr(clock, "now_kst", lambda: NOW)
    return sign_in("Receptionist")


@pytest.fixture
def visit(db, kim, dr_lee):
    """Kim's Completed visit with Dr. Lee this morning, not billed yet."""
    return add_appointment(db, kim, dr_lee, datetime(2026, 12, 7, 10, 0),
                           status="Completed")


def new_bill(client, appointment, amount):
    return client.post(f"/bills/new/{appointment.id}",
                       data={"amount": amount})


def bills_of(appointment):
    return Bill.query.filter_by(appointment_id=appointment.id).all()


def test_bill_of_45000_for_completed_visit(desk, db, visit):
    """Given a Completed appointment, when the Receptionist enters an
    amount of 45,000 KRW, then one Unpaid bill exists (US-10, FR-16)."""
    page = desk.get(f"/bills/new/{visit.id}").get_data(as_text=True)
    assert "Create bill: Kim Min-jun" in page
    response = new_bill(desk, visit, "45,000")
    [bill] = bills_of(visit)
    assert (bill.amount, bill.status, bill.paid_date) == (45000,
                                                          "Unpaid", None)
    assert response.headers["Location"].endswith(f"/bills/{bill.id}")
    page = desk.get(response.headers["Location"]).get_data(as_text=True)
    assert "Bill saved: 45,000 KRW, Unpaid." in page
    assert "45,000 KRW" in page and "Mark paid" in page


@pytest.mark.parametrize("amount", ["0", "10,000,001", "10000001", "-5",
                                    "45000.5", "45,00", "abc", ""])
def test_amount_outside_1_to_10_million_is_refused(desk, db, visit, amount):
    """Given an amount of 0 or 10,000,001 KRW, when the Receptionist
    saves, then the bill is refused (US-10, FR-16, A3)."""
    response = new_bill(desk, visit, amount)
    assert response.status_code == 200
    assert ("Amount: use a whole number of won from 1 to 10,000,000."
            in response.get_data(as_text=True))
    assert bills_of(visit) == []


@pytest.mark.parametrize("amount, saved", [("1", 1),
                                           ("10,000,000", 10_000_000),
                                           ("10000000", 10_000_000)])
def test_amount_edges_are_accepted(desk, db, visit, amount, saved):
    new_bill(desk, visit, amount)
    assert [b.amount for b in bills_of(visit)] == [saved]


def test_change_amount_while_unpaid_refused_when_paid(desk, db, visit):
    """Given an Unpaid bill, when the Receptionist changes the amount,
    then the new amount is saved; given a Paid bill, the change is
    refused (US-10, FR-16)."""
    bill = add_bill(db, visit, 45000)
    db.session.commit()
    response = desk.post(f"/bills/{bill.id}/amount",
                         data={"amount": "50,000"})
    page = desk.get(response.headers["Location"]).get_data(as_text=True)
    assert "Amount changed: 50,000 KRW." in page
    assert db.session.get(Bill, bill.id).amount == 50000
    bill.mark_paid(date(2026, 12, 7))
    db.session.commit()
    response = desk.post(f"/bills/{bill.id}/amount",
                         data={"amount": "60,000"})
    assert "A Paid bill can&#39;t be changed." in response.get_data(
        as_text=True)
    assert db.session.get(Bill, bill.id).amount == 50000
    page = desk.get(f"/bills/{bill.id}").get_data(as_text=True)
    assert "Change amount" not in page and "Mark paid" not in page
    assert "This bill is Paid and final." in page


def test_change_amount_with_a_wrong_amount(desk, db, visit):
    bill = add_bill(db, visit, 45000)
    db.session.commit()
    response = desk.post(f"/bills/{bill.id}/amount", data={"amount": "0"})
    assert "Amount: use a whole number" in response.get_data(as_text=True)
    assert db.session.get(Bill, bill.id).amount == 45000


@pytest.mark.parametrize("on_create", [True, False])
def test_amount_error_is_under_the_field_and_linked(desk, db, visit,
                                                    on_create):
    """A wrong amount is shown under the amount field, linked to it with
    aria-describedby, not in the bar at the top (DESIGN.md §5; UI review
    finding 7)."""
    if on_create:
        response = new_bill(desk, visit, "0")
    else:
        bill = add_bill(db, visit, 45000)
        db.session.commit()
        response = desk.post(f"/bills/{bill.id}/amount", data={"amount": "0"})
    page = response.get_data(as_text=True)
    assert ('<div class="mc-field-error" id="amount-error">Amount: use a '
            'whole number') in page
    assert 'aria-describedby="amount-error"' in page
    assert 'aria-invalid="true"' in page
    assert page.count("Amount: use a whole number") == 1


def test_second_bill_for_same_appointment_is_refused(desk, db, visit):
    """Given that bill exists, when the Receptionist creates a second bill
    for the same appointment, then it is refused (US-10, FR-16)."""
    first = add_bill(db, visit, 45000)
    db.session.commit()
    # The page sends the Receptionist to the existing bill...
    response = new_bill(desk, visit, "30,000")
    assert response.headers["Location"].endswith(f"/bills/{first.id}")
    assert [b.amount for b in bills_of(visit)] == [45000]
    # ...and the service refuses it too.
    with pytest.raises(BillingError, match="already has a bill"):
        BillingService(db).create(visit, "30000")


def test_mark_paid_saves_todays_date(desk, db, visit):
    """Given an Unpaid bill, when the Receptionist marks it Paid, then the
    status is Paid and the payment date is saved (US-10, FR-17)."""
    bill = add_bill(db, visit, 45000)
    db.session.commit()
    response = desk.post(f"/bills/{bill.id}/pay")
    page = desk.get(response.headers["Location"]).get_data(as_text=True)
    assert "Paid: 45,000 KRW on Mon 7 Dec 2026." in page
    paid = db.session.get(Bill, bill.id)
    assert (paid.status, paid.paid_date) == ("Paid", date(2026, 12, 7))
    response = desk.post(f"/bills/{bill.id}/pay")  # Paid is final
    page = desk.get(response.headers["Location"]).get_data(as_text=True)
    assert "This bill is already Paid." in page
    assert db.session.get(Bill, bill.id).paid_date == date(2026, 12, 7)


def test_mark_paid_asks_first(desk, db, visit):
    """Given an Unpaid bill, when the Receptionist clicks "Mark paid", then
    a confirm page shows the bill and nothing is paid yet; only the POST
    from that page pays it (US-10, FR-17; UI review finding 3)."""
    bill = add_bill(db, visit, 45000)
    db.session.commit()
    page = desk.get(f"/bills/{bill.id}").get_data(as_text=True)
    assert f'href="/bills/{bill.id}/pay"' in page
    response = desk.get(f"/bills/{bill.id}/pay")
    page = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "Mark this bill paid?" in page
    assert "45,000 KRW" in page
    assert f'action="/bills/{bill.id}/pay"' in page
    assert "Keep it unpaid" in page
    assert db.session.get(Bill, bill.id).status == "Unpaid"
    desk.post(f"/bills/{bill.id}/pay")
    assert db.session.get(Bill, bill.id).status == "Paid"


def test_confirm_page_for_a_paid_bill_goes_back(desk, db, visit):
    """A Paid bill is final: its confirm page sends the user back to the
    bill with the reason (FR-17)."""
    bill = add_bill(db, visit, 45000)
    bill.mark_paid(date(2026, 12, 7))
    db.session.commit()
    response = desk.get(f"/bills/{bill.id}/pay")
    assert response.status_code == 302
    assert response.headers["Location"].endswith(f"/bills/{bill.id}")
    page = desk.get(response.headers["Location"]).get_data(as_text=True)
    assert "This bill is already Paid." in page
    assert "Mark this bill paid?" not in page


@pytest.mark.parametrize("role", ["Admin", "Doctor", "Patient"])
def test_pay_confirm_page_returns_403_for_other_roles(sign_in, db, visit,
                                                      role):
    """Only the Receptionist sees the confirm page (FR-02)."""
    bill = add_bill(db, visit, 45000)
    db.session.commit()
    assert sign_in(role).get(f"/bills/{bill.id}/pay").status_code == 403


def test_check_can_pay(db, bill):
    """BillingService.check_can_pay: fine while Unpaid, refused when
    Paid."""
    service = BillingService(db)
    service.check_can_pay(bill)
    bill.mark_paid(date(2026, 12, 7))
    with pytest.raises(BillingError, match="already Paid"):
        service.check_can_pay(bill)


@pytest.mark.parametrize("status", ["Booked", "Cancelled"])
def test_only_a_completed_visit_can_be_billed(desk, db, kim, dr_lee,
                                              status):
    appointment = add_appointment(db, kim, dr_lee,
                                  datetime(2026, 12, 7, 15, 0),
                                  status=status)
    db.session.commit()
    for method in ("get", "post"):
        response = getattr(desk, method)(f"/bills/new/{appointment.id}",
                                         data={"amount": "45000"})
        assert response.status_code == 302
        page = desk.get(response.headers["Location"]).get_data(
            as_text=True)
        assert (f"Only a Completed appointment can be billed; this one is "
                f"{status}.") in page
    assert bills_of(appointment) == []


def test_day_page_links_to_bills(desk, db, visit):
    page = desk.get("/appointments/?date=2026-12-07").get_data(as_text=True)
    assert f"/bills/new/{visit.id}" in page
    bill = add_bill(db, visit, 45000)
    db.session.commit()
    page = desk.get("/appointments/?date=2026-12-07").get_data(as_text=True)
    assert f"/bills/{bill.id}" in page and "Unpaid</span>" in page


def test_unknown_bill_or_appointment_is_404(desk, db):
    assert desk.get("/bills/999").status_code == 404
    assert desk.get("/bills/new/999").status_code == 404
    assert desk.post("/bills/999/pay").status_code == 404
    assert desk.post("/bills/999/amount").status_code == 404


@pytest.mark.parametrize("role", ["Admin", "Doctor", "Patient"])
def test_bill_pages_return_403_for_other_roles(sign_in, db, visit, role):
    """Only the Receptionist bills (Section 3.2, FR-02)."""
    bill = add_bill(db, visit, 45000)
    db.session.commit()
    client = sign_in(role)
    assert client.get(f"/bills/{bill.id}").status_code == 403
    assert client.get(f"/bills/new/{visit.id}").status_code == 403
    for path in (f"/bills/new/{visit.id}", f"/bills/{bill.id}/amount",
                 f"/bills/{bill.id}/pay"):
        assert client.post(path, data={"amount": "1"}).status_code == 403
    assert (bill.amount, bill.status) == (45000, "Unpaid")


# --- BillingService (component tests) ------------------------------------

@pytest.mark.parametrize("text, amount", [
    ("45000", 45000), (" 45,000 ", 45000), ("1", 1),
    ("10,000,000", 10_000_000), ("1,000", 1000)])
def test_parse_amount_accepts(db, text, amount):
    assert BillingService(db).parse_amount(text) == amount


@pytest.mark.parametrize("text", ["0", "10000001", "4,5000", "1,0000",
                                  "45 000", "₩45000", None, "12.0"])
def test_parse_amount_refuses(db, text):
    with pytest.raises(BillingError):
        BillingService(db).parse_amount(text)


def test_billing_service_create_and_pay(db, visit, monkeypatch):
    monkeypatch.setattr(clock, "now_kst", lambda: NOW)
    service = BillingService(db)
    bill = service.create(visit, "45,000")
    assert (bill.amount, bill.status) == (45000, "Unpaid")
    service.update_amount(bill, "47000")
    service.mark_paid(bill)
    assert (bill.status, bill.paid_date) == ("Paid", date(2026, 12, 7))
    with pytest.raises(BillingError, match="Paid bill"):
        service.update_amount(bill, "1")
    with pytest.raises(BillingError, match="already Paid"):
        service.mark_paid(bill)


def test_unique_column_is_the_second_guard(db, visit, monkeypatch):
    """If two bills were checked at the same moment, the unique
    appointment_id column still refuses the second one."""
    service = BillingService(db)
    add_bill(db, visit, 45000)
    db.session.commit()
    monkeypatch.setattr(service, "check_can_bill", lambda appointment: None)
    with pytest.raises(BillingError, match="already has a bill"):
        service.create(visit, "30000")
    assert [b.amount for b in bills_of(visit)] == [45000]
