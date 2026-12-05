"""Pages students and affiliates see."""
import json
import logging

from flask import (Blueprint, abort, current_app, g, redirect, render_template,
                   request, url_for)

from . import REF_COOKIE, logic, paystack, payouts
from .db import get_db

bp = Blueprint("public", __name__)
log = logging.getLogger(__name__)


# Referral link capture

@bp.before_app_request
def capture_referral():
    g.referrer = None
    db = get_db()
    existing = logic.affiliate_by_code(db, request.cookies.get(REF_COOKIE, ""))
    incoming = request.args.get("ref")
    if incoming and request.method == "GET":
        affiliate = logic.affiliate_by_code(db, incoming)
        if affiliate and (existing is None or existing["id"] != affiliate["id"]):
            if existing is None:
                # First link this browser used: remember it and count the click.
                db.execute("UPDATE affiliates SET clicks = clicks + 1 WHERE id = ?", (affiliate["id"],))
                db.commit()
                g.set_ref = affiliate["code"]
                existing = affiliate
    g.referrer = existing


@bp.after_app_request
def store_referral(response):
    code = g.pop("set_ref", None)
    if code:
        days = int(logic.get_settings(get_db()).get("cookie_days", 60))
        response.set_cookie(REF_COOKIE, code, max_age=days * 86400, httponly=True, samesite="Lax",
                            secure=current_app.config["SESSION_COOKIE_SECURE"])
    return response


def _base_url():
    return current_app.config["BASE_URL"] or request.host_url.rstrip("/")


def _referral_context():
    settings = logic.get_settings(get_db())
    return {"referrer": g.referrer, "referral_discount": settings.get("referral_discount", 0),
            "settings": settings}


# Pages

@bp.route("/")
def index():
    services = get_db().execute("SELECT * FROM services WHERE active = 1 ORDER BY sort, id").fetchall()
    return render_template("index.html", services=services, **_referral_context())


@bp.route("/r/<code>")
def short_link(code):
    return redirect(url_for("public.index", ref=logic.clean_code(code)))


@bp.route("/book", methods=["GET", "POST"])
def book():
    db = get_db()
    services = db.execute("SELECT * FROM services WHERE active = 1 ORDER BY sort, id").fetchall()
    form = request.form if request.method == "POST" else {"service_id": request.args.get("service", "")}
    error = None
    if request.method == "POST":
        if not request.form.get("agree"):
            error = "Please confirm that you have read and agree to the terms."
        else:
            try:
                ref_code = g.referrer["code"] if g.referrer else ""
                booking_id, payment = logic.create_booking(
                    db,
                    service_id=request.form.get("service_id", type=int),
                    name=request.form.get("name", ""),
                    email=request.form.get("email", ""),
                    phone=request.form.get("phone", ""),
                    institution=request.form.get("institution", ""),
                    programme=request.form.get("programme", ""),
                    topic=request.form.get("topic", ""),
                    notes=request.form.get("notes", ""),
                    preferred_date=request.form.get("preferred_date", ""),
                    preferred_time=request.form.get("preferred_time", ""),
                    mode=request.form.get("mode", ""),
                    ref_code=ref_code,
                    level=request.form.get("level", ""),
                )
            except logic.BookingError as exc:
                error = str(exc)
            else:
                return _start_checkout(payment)
    return render_template("book.html", services=services, form=form, error=error, levels=logic.LEVELS,
                           first_part_percent=logic.get_settings(db).get("first_part_percent", 50),
                           time_slots=logic.TIME_SLOTS, modes=logic.MODES, **_referral_context())


def _payment_context(payment):
    db = get_db()
    booking = db.execute("SELECT * FROM bookings WHERE id = ?", (payment["booking_id"],)).fetchone()
    student = db.execute("SELECT * FROM students WHERE id = ?", (booking["student_id"],)).fetchone()
    return booking, student


def _start_checkout(payment):
    """Send the student to Paystack. On failure show the pay page with the error."""
    db = get_db()
    booking, student = _payment_context(payment)
    reference = logic.new_attempt(db, payment["id"])
    try:
        url = paystack.initialize(
            email=student["email"],
            amount_pesewas=payment["amount_pesewas"],
            reference=reference,
            callback_url=_base_url() + url_for("public.payment_callback"),
            metadata={"booking_id": booking["id"], "payment_id": payment["id"],
                      "service": payment["description"], "student": student["name"]},
        )
    except paystack.PaystackError as exc:
        return render_template("pay.html", payment=payment, booking=booking, student=student,
                               error=str(exc)), 502
    return redirect(url)


@bp.route("/pay/<token>", methods=["GET", "POST"])
def pay(token):
    db = get_db()
    payment = db.execute("SELECT * FROM payments WHERE token = ?", (token,)).fetchone()
    if payment is None:
        abort(404, "This payment link is not valid. Please check the link or contact us.")
    if request.method == "POST" and payment["status"] == "pending":
        return _start_checkout(payment)
    booking, student = _payment_context(payment)
    return render_template("pay.html", payment=payment, booking=booking, student=student, error=None)


@bp.route("/payment/callback")
def payment_callback():
    reference = request.args.get("reference") or request.args.get("trxref") or ""
    db = get_db()
    payment = logic.payment_by_reference(db, reference)
    if payment is None:
        abort(404, "We could not find this payment.")
    booking, student = _payment_context(payment)
    error = None
    if payment["status"] != "success":
        try:
            data = paystack.verify(reference)
            payment = logic.confirm_payment(db, reference, data)
        except (paystack.PaystackError, logic.BookingError) as exc:
            error = str(exc)
    booking, student = _payment_context(payment)
    return render_template("payment_result.html", payment=payment, booking=booking,
                           student=student, error=error)


@bp.route("/webhooks/paystack", methods=["POST"])
def paystack_webhook():
    raw = request.get_data()
    if not paystack.valid_signature(raw, request.headers.get("x-paystack-signature", "")):
        abort(401)
    try:
        event = json.loads(raw)
    except ValueError:
        abort(400)
    if event.get("event") == "charge.success":
        data = event.get("data") or {}
        reference = data.get("reference", "")
        try:
            logic.confirm_payment(get_db(), reference, data)
        except logic.BookingError as exc:
            log.warning("Webhook for %s not applied: %s", reference, exc)
    elif event.get("event", "").startswith("transfer."):
        payouts.handle_transfer_event(get_db(), event["event"], event.get("data") or {})
    return "", 200


@bp.route("/terms")
def terms():
    settings = logic.get_settings(get_db())
    return render_template("terms.html", settings=settings)


@bp.route("/affiliates")
def affiliate_info():
    settings = logic.get_settings(get_db())
    return render_template("affiliate_terms.html", settings=settings)
