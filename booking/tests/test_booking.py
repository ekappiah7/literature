import hashlib
import hmac
import json
import re
from datetime import timedelta

import pytest

from booking_app import create_app, logic, payouts
from booking_app.db import connect

SECRET = "sk_test_dummy"


# Fixed test prices, so the tests do not change when the real prices do.
TEST_PRICES = {1: 30000, 2: 35000, 3: 40000, 4: 60000, 5: 40000, 6: 35000}


@pytest.fixture
def app(tmp_path):
    app = create_app({
        "TESTING": True,
        "DATABASE_PATH": str(tmp_path / "t.db"),
        "SECRET_KEY": "test",
        "ADMIN_PASSWORD": "pw",
        "PAYSTACK_SECRET_KEY": SECRET,
        "BASE_URL": "http://localhost",
    })
    conn = connect(app.config["DATABASE_PATH"])
    for sid, price in TEST_PRICES.items():
        conn.execute("UPDATE services SET price_pesewas = ?, price_masters_pesewas = 0, price_phd_pesewas = 0,"
                     " part_pay = 0 WHERE id = ?", (price, sid))
    conn.commit()
    conn.close()
    return app


@pytest.fixture
def db(app):
    conn = connect(app.config["DATABASE_PATH"])
    yield conn
    conn.close()


def add_affiliate(db, code="KOFI23", email="kofi@example.com", phone="0241111111"):
    db.execute("INSERT INTO affiliates (name, email, phone, momo_number, code, created_at)"
               " VALUES ('Kofi', ?, ?, ?, ?, '2026-01-01T00:00:00+00:00')", (email, phone, phone, code))
    db.commit()
    return db.execute("SELECT id FROM affiliates WHERE code = ?", (code,)).fetchone()[0]


def book(db, email="ama@example.com", phone="0559999999", ref="KOFI23", service_id=1, now=None, level="ug"):
    return logic.create_booking(
        db, service_id=service_id, name="Ama Mensah", email=email, phone=phone, institution="KsTU",
        programme="BSc", topic="t", notes="", preferred_date="", preferred_time="", mode="", ref_code=ref,
        level=level, now=now)


def pay(db, payment, fee=600, now=None):
    ref = logic.new_attempt(db, payment["id"])
    data = {"status": "success", "currency": "GHS", "amount": payment["amount_pesewas"], "fees": fee}
    return logic.confirm_payment(db, ref, data, now=now)


def commissions(db):
    return db.execute("SELECT * FROM commissions ORDER BY id").fetchall()


def test_first_booking_earns_first_rate_on_net_amount(db):
    add_affiliate(db)
    _bid, payment = book(db)
    assert payment["amount_pesewas"] == 30000
    pay(db, payment, fee=600)
    (c,) = commissions(db)
    assert c["kind"] == "first"
    assert c["base_pesewas"] == 29400
    assert c["amount_pesewas"] == 2940  # 10% of GHS 294.00


def test_part_payments_on_first_booking_all_earn_first_rate(db):
    add_affiliate(db)
    booking_id, payment = book(db)
    pay(db, payment, fee=0)
    extra = logic.add_payment(db, booking_id, 50000, "Chapter 4")
    db.commit()
    pay(db, extra, fee=0)
    assert [c["kind"] for c in commissions(db)] == ["first", "first"]
    assert commissions(db)[1]["amount_pesewas"] == 5000


def test_later_booking_earns_repeat_rate_then_stops(db):
    add_affiliate(db)
    t0 = logic.utcnow()
    _b, p1 = book(db, now=t0)
    pay(db, p1, fee=0, now=t0)
    _b, p2 = book(db, ref="", now=t0 + timedelta(days=30))
    pay(db, p2, fee=0, now=t0 + timedelta(days=30))
    _b, p3 = book(db, ref="", now=t0 + timedelta(days=400))
    pay(db, p3, fee=0, now=t0 + timedelta(days=400))
    rows = commissions(db)
    assert [c["kind"] for c in rows] == ["first", "repeat"]
    assert rows[1]["amount_pesewas"] == 1500  # 5% of GHS 300


def test_self_referral_earns_nothing(db):
    add_affiliate(db)
    _b, payment = book(db, email="KOFI@example.com")
    pay(db, payment)
    _b, payment = book(db, email="other@example.com", phone="+233 24 111 1111")
    pay(db, payment)
    assert commissions(db) == []


def test_existing_paying_client_cannot_be_claimed_later(db):
    _b, payment = book(db, ref="")
    pay(db, payment)
    add_affiliate(db)
    _b, payment = book(db, ref="KOFI23")
    pay(db, payment)
    assert commissions(db) == []


def test_first_link_wins(db):
    first = add_affiliate(db)
    add_affiliate(db, code="YAA10", email="yaa@example.com", phone="0201234567")
    book(db, ref="KOFI23")
    _b, payment = book(db, ref="YAA10")
    pay(db, payment)
    assert commissions(db)[0]["affiliate_id"] == first


def test_wrong_amount_is_rejected_and_confirm_is_idempotent(db):
    add_affiliate(db)
    _b, payment = book(db)
    ref = logic.new_attempt(db, payment["id"])
    with pytest.raises(logic.BookingError):
        logic.confirm_payment(db, ref, {"status": "success", "currency": "GHS", "amount": 100})
    data = {"status": "success", "currency": "GHS", "amount": 30000, "fees": 0}
    logic.confirm_payment(db, ref, data)
    logic.confirm_payment(db, ref, data)
    assert len(commissions(db)) == 1


def test_referral_discount(db):
    add_affiliate(db)
    logic.save_settings(db, {"referral_discount": 5})
    _b, payment = book(db)
    assert payment["amount_pesewas"] == 28500
    assert payment["discount_pesewas"] == 1500


def test_hold_refund_and_payout(db):
    aff = add_affiliate(db)
    t0 = logic.utcnow()
    for i in range(2):
        _b, payment = book(db, email=f"s{i}@example.com", phone=f"050000000{i}", now=t0)
        pay(db, payment, fee=0, now=t0)
    with pytest.raises(logic.BookingError):  # still on hold
        logic.record_payout(db, aff, "MOMO1", now=t0 + timedelta(days=1))
    first_payment = commissions(db)[0]["payment_id"]
    logic.refund_payment(db, first_payment)
    later = t0 + timedelta(days=15)
    balance = [r for r in logic.affiliate_balances(db, now=later) if r["id"] == aff][0]
    assert balance["payable"] == 3000
    # GHS 30 is below the GHS 50 minimum
    with pytest.raises(logic.BookingError):
        logic.record_payout(db, aff, "MOMO1", now=later)
    logic.save_settings(db, {"min_payout": 20})
    _pid, total = logic.record_payout(db, aff, "MOMO1", now=later)
    assert total == 3000
    assert [c["status"] for c in commissions(db)] == ["void", "paid"]


def test_phone_normalisation():
    assert logic.normalize_phone("+233 24 123 4567") == "0241234567"
    assert logic.normalize_phone("024-123-4567") == "0241234567"
    assert logic.normalize_phone("241234567") == "0241234567"


# Web flow

def csrf(client, path):
    html = client.get(path).get_data(as_text=True)
    return re.search(r'name="_csrf" value="([^"]+)"', html).group(1)


def test_referral_link_booking_and_webhook(app, db, monkeypatch):
    add_affiliate(db)
    client = app.test_client()
    resp = client.get("/r/KOFI23")
    assert resp.status_code == 302
    page = client.get(resp.headers["Location"])
    assert "referred you" in page.get_data(as_text=True)
    assert db.execute("SELECT clicks FROM affiliates").fetchone()[0] == 1

    started = {}

    def fake_initialize(**kw):
        started.update(kw)
        return "https://checkout.paystack.com/abc"

    monkeypatch.setattr("booking_app.paystack.initialize", fake_initialize)
    token = csrf(client, "/book")
    resp = client.post("/book", data={"level": "ug",
        "_csrf": token, "service_id": "3", "name": "Ama Mensah", "email": "ama@example.com",
        "phone": "0559999999", "agree": "1"})
    assert resp.status_code == 302 and resp.headers["Location"].startswith("https://checkout.paystack.com")
    assert started["amount_pesewas"] == 40000
    assert started["callback_url"] == "http://localhost/payment/callback"

    body = json.dumps({"event": "charge.success", "data": {
        "reference": started["reference"], "status": "success", "currency": "GHS",
        "amount": 40000, "fees": 800, "channel": "mobile_money"}}).encode()
    bad = client.post("/webhooks/paystack", data=body, headers={"x-paystack-signature": "nope"})
    assert bad.status_code == 401
    sig = hmac.new(SECRET.encode(), body, hashlib.sha512).hexdigest()
    ok = client.post("/webhooks/paystack", data=body, headers={"x-paystack-signature": sig})
    assert ok.status_code == 200
    c = db.execute("SELECT * FROM commissions").fetchone()
    assert c["amount_pesewas"] == 3920

    # The student's return trip shows success without calling Paystack again.
    result = client.get(f"/payment/callback?reference={started['reference']}")
    assert "Payment received" in result.get_data(as_text=True)


def test_booking_requires_agreement_and_csrf(app):
    client = app.test_client()
    assert client.post("/book", data={"name": "x"}).status_code == 400
    token = csrf(client, "/book")
    resp = client.post("/book", data={"_csrf": token, "service_id": "1", "name": "A",
                                      "email": "a@b.co", "phone": "0241234567"})
    assert "agree to the terms" in resp.get_data(as_text=True)


def test_admin_pages_need_login_and_render(app, db):
    add_affiliate(db)
    _b, payment = book(db)
    pay(db, payment)
    client = app.test_client()
    assert client.get("/admin/").status_code == 302
    token = csrf(client, "/admin/login")
    assert client.post("/admin/login", data={"_csrf": token, "password": "pw"}).status_code == 302
    for path in ["/admin/", "/admin/bookings", "/admin/bookings/1", "/admin/affiliates",
                 "/admin/affiliates/1/edit", "/admin/affiliates/new", "/admin/services",
                 "/admin/settings", "/admin/export/payments.csv", "/admin/export/commissions.csv",
                 "/terms", "/affiliates", "/partner/join", "/partner/login", "/partner/forgot"]:
        assert client.get(path).status_code == 200, path


# Stage two: affiliate accounts and Paystack payouts

def signup(db, email="esi@example.com", **kw):
    data = dict(name="Esi Ofori", email=email, phone="0207777777", momo_number="0247777777",
                momo_network="MTN MoMo", momo_name="Esi Ofori", institution="UCC",
                how_share="Class group", password="longenough")
    data.update(kw)
    return logic.register_affiliate(db, **data)


def test_signup_needs_approval_before_link_works(db):
    a = signup(db)
    assert a["approval"] == "pending" and a["active"] == 0
    assert logic.affiliate_by_code(db, a["code"]) is None
    with pytest.raises(logic.BookingError, match="reviewed"):
        logic.authenticate_affiliate(db, "esi@example.com", "longenough")
    db.execute("UPDATE affiliates SET approval = 'approved', active = 1 WHERE id = ?", (a["id"],))
    db.commit()
    assert logic.authenticate_affiliate(db, "ESI@example.com", "longenough")["id"] == a["id"]
    with pytest.raises(logic.BookingError):
        logic.authenticate_affiliate(db, "esi@example.com", "wrong-password")
    with pytest.raises(logic.BookingError, match="already"):
        signup(db)


def test_signup_without_approval_when_setting_off(db):
    logic.save_settings(db, {"approve_signups": 0})
    a = signup(db)
    assert a["approval"] == "approved" and logic.affiliate_by_code(db, a["code"])


def test_password_reset_token(db):
    aff = add_affiliate(db)
    token = logic.create_reset_token(db, aff)
    assert logic.affiliate_by_reset_token(db, token)["id"] == aff
    logic.set_password(db, aff, "newpassword")
    assert logic.affiliate_by_reset_token(db, token) is None
    assert logic.authenticate_affiliate(db, "kofi@example.com", "newpassword")


def make_payable(db, aff, count=2):
    t0 = logic.utcnow() - timedelta(days=30)
    for i in range(count):
        _b, payment = book(db, email=f"p{i}@example.com", phone=f"050100000{i}", now=t0)
        pay(db, payment, fee=0, now=t0)


def test_paystack_payout_success_and_webhook(app, db, monkeypatch):
    aff = add_affiliate(db)
    db.execute("UPDATE affiliates SET momo_network = 'MTN MoMo', momo_name = 'Kofi' WHERE id = ?", (aff,))
    db.commit()
    make_payable(db, aff)  # 2 x GHS 30 = GHS 60
    calls = {}
    monkeypatch.setattr("booking_app.paystack.create_momo_recipient", lambda *a: "RCP_1")

    def fake_transfer(recipient, amount, reference, reason):
        calls.update(recipient=recipient, amount=amount, reference=reference)
        return {"status": "pending", "transfer_code": "TRF_1"}

    monkeypatch.setattr("booking_app.paystack.transfer", fake_transfer)
    with app.app_context():
        payout_id, total, status = payouts.pay_with_paystack(db, aff)
        assert (total, status, calls["amount"], calls["recipient"]) == (6000, "processing", 6000, "RCP_1")
        assert {c["status"] for c in commissions(db)} == {"processing"}
        # A second run while the first is in flight pays nothing more.
        with pytest.raises(logic.BookingError, match="nothing payable"):
            payouts.pay_with_paystack(db, aff)

    client = app.test_client()
    body = json.dumps({"event": "transfer.success", "data": {"reference": calls["reference"]}}).encode()
    sig = hmac.new(SECRET.encode(), body, hashlib.sha512).hexdigest()
    assert client.post("/webhooks/paystack", data=body, headers={"x-paystack-signature": sig}).status_code == 200
    assert {c["status"] for c in commissions(db)} == {"paid"}
    assert db.execute("SELECT status FROM payouts").fetchone()[0] == "paid"


def test_failed_transfer_returns_commission_to_payable(app, db, monkeypatch):
    aff = add_affiliate(db)
    db.execute("UPDATE affiliates SET momo_network = 'Telecel Cash' WHERE id = ?", (aff,))
    db.commit()
    make_payable(db, aff)
    monkeypatch.setattr("booking_app.paystack.create_momo_recipient", lambda *a: "RCP_1")
    monkeypatch.setattr("booking_app.paystack.transfer", lambda *a: {"status": "pending", "transfer_code": "T"})
    with app.app_context():
        payout_id, _total, _status = payouts.pay_with_paystack(db, aff)
    reference = db.execute("SELECT reference FROM payouts WHERE id = ?", (payout_id,)).fetchone()[0]
    payouts.handle_transfer_event(db, "transfer.failed", {"reference": reference})
    assert {c["status"] for c in commissions(db)} == {"pending"}
    assert db.execute("SELECT status FROM payouts").fetchone()[0] == "failed"

    # A refused transfer also leaves the money payable.
    from booking_app.paystack import PaystackError

    def refuse(*a):
        raise PaystackError("Insufficient balance")
    monkeypatch.setattr("booking_app.paystack.transfer", refuse)
    with app.app_context(), pytest.raises(logic.BookingError, match="Insufficient"):
        payouts.pay_with_paystack(db, aff)
    assert {c["status"] for c in commissions(db)} == {"pending"}


def test_partner_portal_flow(app, db):
    client = app.test_client()
    token = csrf(client, "/partner/join")
    resp = client.post("/partner/join", data={
        "_csrf": token, "name": "Esi Ofori", "email": "esi@example.com", "phone": "0207777777",
        "momo_number": "0247777777", "momo_network": "MTN MoMo", "momo_name": "Esi Ofori",
        "password": "longenough", "password2": "longenough", "agree": "1"})
    assert "being reviewed" in resp.get_data(as_text=True) or "review every application" in resp.get_data(as_text=True)
    db.execute("UPDATE affiliates SET approval = 'approved', active = 1")
    db.commit()
    aff = db.execute("SELECT * FROM affiliates").fetchone()
    _b, payment = book(db, ref=aff["code"])
    pay(db, payment)
    token = csrf(client, "/partner/login")
    resp = client.post("/partner/login", data={"_csrf": token, "email": "esi@example.com", "password": "longenough"})
    assert resp.status_code == 302
    page = client.get("/partner/").get_data(as_text=True)
    assert f"/r/{aff['code']}" in page
    assert "A. M." in page and "Ama" not in page  # initials only
    assert client.get("/partner/profile").status_code == 200


def test_level_prices_and_two_part_payment(db):
    db.execute("UPDATE services SET price_pesewas = 100000, price_masters_pesewas = 200000,"
               " price_phd_pesewas = 500000, part_pay = 1 WHERE id = 4")
    db.execute("UPDATE services SET price_masters_pesewas = 0 WHERE id = 1")
    db.commit()
    # A blank master's price falls back to the base price; small services are paid in full.
    _, p = book(db, ref="", service_id=1, level="masters")
    assert p["amount_pesewas"] == 30000
    # Bigger services: 50% up front, then the balance on request.
    booking_id, p = book(db, email="kwame@example.com", phone="0201234567", ref="", service_id=4, level="phd")
    assert p["amount_pesewas"] == 250000
    assert "PhD" in p["description"] and "first part" in p["description"]
    booking = db.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
    assert booking["level"] == "phd" and booking["price_pesewas"] == 500000
    assert logic.booking_totals(db, booking)["requested"] == 250000  # first part not yet paid
    pay(db, p)
    balance = logic.request_balance(db, booking)
    assert balance["amount_pesewas"] == 250000
    with pytest.raises(logic.BookingError):
        logic.request_balance(db, booking)
    pay(db, balance)
    totals = logic.booking_totals(db, booking)
    assert totals["paid"] == 500000 and totals["balance"] == 0


def test_level_is_required(db):
    with pytest.raises(logic.BookingError):
        book(db, ref="", level="")


def test_price_update_moves_placeholder_prices_once(tmp_path):
    from booking_app.db import SCHEMA, apply_price_update
    conn = connect(str(tmp_path / "old.db"))
    conn.executescript(SCHEMA)
    from booking_app.db import migrate
    migrate(conn)
    conn.execute("INSERT INTO services (name, price_pesewas) VALUES ('Data analysis', 60000)")
    conn.execute("INSERT INTO services (name, price_pesewas) VALUES ('Literature review', 99900)")
    apply_price_update(conn)
    rows = {r["name"]: r for r in conn.execute("SELECT * FROM services")}
    assert rows["Data analysis"]["price_pesewas"] == 100000 and rows["Data analysis"]["part_pay"] == 1
    assert rows["Literature review"]["price_pesewas"] == 99900  # an edited price is left alone
    assert rows["Full package, proposal to defence"]["price_phd_pesewas"] == 1000000
    conn.execute("UPDATE services SET price_pesewas = 12300 WHERE name = 'Data analysis'")
    apply_price_update(conn)  # second run changes nothing
    assert conn.execute("SELECT price_pesewas FROM services WHERE name = 'Data analysis'").fetchone()[0] == 12300
    conn.close()
