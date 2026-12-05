import hashlib
import hmac
import json
import re
from datetime import timedelta

import pytest

from booking_app import create_app, logic
from booking_app.db import connect

SECRET = "sk_test_dummy"


@pytest.fixture
def app(tmp_path):
    return create_app({
        "TESTING": True,
        "DATABASE_PATH": str(tmp_path / "t.db"),
        "SECRET_KEY": "test",
        "ADMIN_PASSWORD": "pw",
        "PAYSTACK_SECRET_KEY": SECRET,
        "BASE_URL": "http://localhost",
    })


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


def book(db, email="ama@example.com", phone="0559999999", ref="KOFI23", service_id=1, now=None):
    return logic.create_booking(
        db, service_id=service_id, name="Ama Mensah", email=email, phone=phone, institution="KTU",
        programme="BSc", topic="t", notes="", preferred_date="", preferred_time="", mode="", ref_code=ref,
        now=now)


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
    resp = client.post("/book", data={
        "_csrf": token, "service_id": "2", "name": "Ama Mensah", "email": "ama@example.com",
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
                 "/terms", "/affiliates"]:
        assert client.get(path).status_code == 200, path
