"""Private admin pages: bookings, payments, affiliates, commissions, settings."""
import csv
import io
import secrets
import time
from functools import wraps

from flask import (Blueprint, Response, abort, current_app, flash, redirect,
                   render_template, request, session, url_for)

from . import logic, payouts
from .db import get_db

bp = Blueprint("admin", __name__, url_prefix="/admin")


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if session.get("admin") is not True:
            return redirect(url_for("admin.login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def _base_url():
    return current_app.config["BASE_URL"] or request.host_url.rstrip("/")


@bp.route("/login", methods=["GET", "POST"])
def login():
    configured = bool(current_app.config["ADMIN_PASSWORD"])
    error = None
    if request.method == "POST":
        password = request.form.get("password", "")
        if configured and secrets.compare_digest(password, current_app.config["ADMIN_PASSWORD"]):
            session.clear()
            session["admin"] = True
            session.permanent = True
            target = request.args.get("next", "")
            return redirect(target if target.startswith("/admin") else url_for("admin.dashboard"))
        time.sleep(1)
        error = "That password is not correct."
    return render_template("admin/login.html", error=error, configured=configured)


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("public.index"))


# Dashboard and commissions

@bp.route("/")
@admin_required
def dashboard():
    db = get_db()
    settings = logic.get_settings(db)
    totals = db.execute(
        """SELECT
             (SELECT COUNT(*) FROM bookings WHERE status != 'awaiting_payment') AS paid_bookings,
             (SELECT COUNT(*) FROM bookings WHERE status IN ('paid', 'scheduled', 'in_progress')) AS open_bookings,
             (SELECT COALESCE(SUM(amount_pesewas), 0) FROM payments WHERE status = 'success') AS received,
             (SELECT COALESCE(SUM(fee_pesewas), 0) FROM payments WHERE status = 'success') AS fees,
             (SELECT COUNT(*) FROM bookings b WHERE b.affiliate_id IS NOT NULL
                AND b.status != 'awaiting_payment') AS referred_bookings"""
    ).fetchone()
    balances = logic.affiliate_balances(db)
    recent = db.execute(
        """SELECT b.*, s.name AS student_name, a.name AS affiliate_name FROM bookings b
           JOIN students s ON s.id = b.student_id LEFT JOIN affiliates a ON a.id = b.affiliate_id
           WHERE b.status != 'awaiting_payment' ORDER BY b.id DESC LIMIT 8"""
    ).fetchall()
    pending = db.execute("SELECT COUNT(*) FROM affiliates WHERE approval = 'pending'").fetchone()[0]
    recent_payouts = db.execute(
        """SELECT po.*, a.name FROM payouts po JOIN affiliates a ON a.id = po.affiliate_id
           ORDER BY po.id DESC LIMIT 6""").fetchall()
    return render_template("admin/dashboard.html", totals=totals, balances=balances, recent=recent,
                           settings=settings, pending=pending, recent_payouts=recent_payouts,
                           paystack_ready=bool(current_app.config["PAYSTACK_SECRET_KEY"]))


@bp.route("/affiliates/<int:affiliate_id>/payout", methods=["POST"])
@admin_required
def payout(affiliate_id):
    try:
        _payout_id, total = logic.record_payout(
            get_db(), affiliate_id, request.form.get("momo_reference", ""), request.form.get("note", ""))
        flash(f"Payout of {logic.fmt_money(total)} recorded.", "ok")
    except logic.BookingError as exc:
        flash(str(exc), "error")
    return redirect(request.form.get("back") or url_for("admin.dashboard"))


@bp.route("/affiliates/<int:affiliate_id>/paystack-payout", methods=["POST"])
@admin_required
def paystack_payout(affiliate_id):
    try:
        _pid, total, status = payouts.pay_with_paystack(get_db(), affiliate_id, current_app.config["BUSINESS_NAME"])
        flash(f"{logic.fmt_money(total)} sent through Paystack"
              f"{'.' if status == 'paid' else '. Paystack will confirm it shortly.'}", "ok")
    except logic.BookingError as exc:
        flash(str(exc), "error")
    return redirect(request.form.get("back") or url_for("admin.dashboard"))


@bp.route("/pay-all", methods=["POST"])
@admin_required
def pay_all():
    results = payouts.pay_all_due(get_db(), current_app.config["BUSINESS_NAME"])
    if not results:
        flash("Nobody is due a payout right now.", "ok")
    for name, message in results:
        flash(f"{name}: {message}", "error" if message.startswith("Not paid") else "ok")
    return redirect(url_for("admin.dashboard"))


# Bookings

@bp.route("/bookings")
@admin_required
def bookings():
    db = get_db()
    status = request.args.get("status", "")
    show_unpaid = request.args.get("unpaid") == "1"
    sql = """SELECT b.*, s.name AS student_name, s.phone AS student_phone, a.name AS affiliate_name,
               (SELECT COALESCE(SUM(amount_pesewas), 0) FROM payments p
                  WHERE p.booking_id = b.id AND p.status = 'success') AS paid_total
             FROM bookings b JOIN students s ON s.id = b.student_id
             LEFT JOIN affiliates a ON a.id = b.affiliate_id WHERE 1 = 1"""
    params = []
    if status:
        sql += " AND b.status = ?"
        params.append(status)
    elif not show_unpaid:
        sql += " AND b.status != 'awaiting_payment'"
    sql += " ORDER BY b.id DESC LIMIT 500"
    rows = db.execute(sql, params).fetchall()
    return render_template("admin/bookings.html", rows=rows, status=status, show_unpaid=show_unpaid)


@bp.route("/bookings/<int:booking_id>", methods=["GET", "POST"])
@admin_required
def booking_detail(booking_id):
    db = get_db()
    booking = db.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
    if booking is None:
        abort(404, "No such booking.")
    if request.method == "POST":
        action = request.form.get("action")
        try:
            if action == "update":
                status = request.form.get("status", booking["status"])
                if status not in logic.BOOKING_STATUSES:
                    raise logic.BookingError("Unknown status.")
                db.execute("UPDATE bookings SET status = ?, admin_notes = ? WHERE id = ?",
                           (status, request.form.get("admin_notes", "").strip(), booking_id))
                db.commit()
                flash("Booking updated.", "ok")
            elif action == "add_payment":
                amount = logic.cedis_to_pesewas(request.form.get("amount", ""))
                desc = request.form.get("description", "").strip() or f"{booking['service_name']}, further payment"
                logic.add_payment(db, booking_id, amount, desc)
                db.commit()
                flash("Payment request created. Copy its link below and send it to the student.", "ok")
            elif action == "request_balance":
                logic.request_balance(db, booking)
                flash("Balance payment link created. Copy it below and send it to the student.", "ok")
            elif action == "refund":
                flash(logic.refund_payment(db, request.form.get("payment_id", type=int)), "ok")
            elif action == "cancel_payment":
                payment_id = request.form.get("payment_id", type=int)
                found = db.execute("SELECT id FROM payments WHERE id = ? AND booking_id = ? AND status = 'pending'",
                                   (payment_id, booking_id)).fetchone()
                if not found:
                    raise logic.BookingError("Only unpaid payment requests can be removed.")
                db.execute("DELETE FROM payment_attempts WHERE payment_id = ?", (payment_id,))
                db.execute("DELETE FROM payments WHERE id = ?", (payment_id,))
                db.commit()
                flash("Unpaid payment request removed.", "ok")
        except logic.BookingError as exc:
            flash(str(exc), "error")
        return redirect(url_for("admin.booking_detail", booking_id=booking_id))

    student = db.execute("SELECT * FROM students WHERE id = ?", (booking["student_id"],)).fetchone()
    affiliate = None
    if booking["affiliate_id"]:
        affiliate = db.execute("SELECT * FROM affiliates WHERE id = ?", (booking["affiliate_id"],)).fetchone()
    payments = db.execute(
        """SELECT p.*, c.amount_pesewas AS commission, c.status AS commission_status, c.kind AS commission_kind
           FROM payments p LEFT JOIN commissions c ON c.payment_id = p.id
           WHERE p.booking_id = ? ORDER BY p.id""", (booking_id,)).fetchall()
    return render_template("admin/booking.html", booking=booking, student=student, affiliate=affiliate,
                           payments=payments, base_url=_base_url(), totals=logic.booking_totals(db, booking),
                           level_label=logic.LEVELS.get(booking["level"], ""))


# Affiliates

@bp.route("/affiliates")
@admin_required
def affiliates():
    db = get_db()
    return render_template("admin/affiliates.html", rows=logic.affiliate_balances(db),
                           settings=logic.get_settings(db), base_url=_base_url())


@bp.route("/affiliates/new", methods=["GET", "POST"])
@bp.route("/affiliates/<int:affiliate_id>/edit", methods=["GET", "POST"])
@admin_required
def affiliate_form(affiliate_id=None):
    db = get_db()
    affiliate = None
    if affiliate_id:
        affiliate = db.execute("SELECT * FROM affiliates WHERE id = ?", (affiliate_id,)).fetchone()
        if affiliate is None:
            abort(404, "No such affiliate.")
    error = None
    form = request.form if request.method == "POST" else (dict(affiliate) if affiliate else {})
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        code = logic.clean_code(request.form.get("code", "")) or logic.suggest_code(db, name)
        fields = (name, logic.normalize_email(request.form.get("email", "")),
                  request.form.get("phone", "").strip(), request.form.get("momo_number", "").strip(),
                  request.form.get("momo_network", ""), request.form.get("momo_name", "").strip(),
                  code, 1 if request.form.get("active") else 0, request.form.get("notes", "").strip())
        clash = db.execute("SELECT id FROM affiliates WHERE code = ? AND id != ?",
                           (code, affiliate_id or 0)).fetchone()
        if not name:
            error = "Enter the affiliate's name."
        elif clash:
            error = f"The code {code} is already in use. Choose another."
        else:
            if affiliate:
                db.execute("""UPDATE affiliates SET name = ?, email = ?, phone = ?, momo_number = ?,
                              momo_network = ?, momo_name = ?, code = ?, active = ?, notes = ? WHERE id = ?""",
                           fields + (affiliate_id,))
            else:
                if fields[1] and db.execute("SELECT 1 FROM affiliates WHERE email = ?", (fields[1],)).fetchone():
                    error = "Another affiliate already uses this email address."
                    return render_template("admin/affiliate_form.html", affiliate=None, form=form, error=error,
                                           networks=logic.MOMO_NETWORKS, history=[], payouts=[],
                                           password_link=None, now="", base_url=_base_url())
                db.execute("""INSERT INTO affiliates (name, email, phone, momo_number, momo_network,
                              momo_name, code, active, notes, created_at, approval)
                              VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'approved')""", fields + (logic.iso(logic.utcnow()),))
            db.commit()
            flash(f"Affiliate saved. Their link is {_base_url()}/r/{code}", "ok")
            return redirect(url_for("admin.affiliates"))
    history = []
    if affiliate:
        history = db.execute(
            """SELECT c.*, p.paid_at, p.description, s.name AS student_name, b.id AS booking_id
               FROM commissions c JOIN payments p ON p.id = c.payment_id
               JOIN bookings b ON b.id = p.booking_id JOIN students s ON s.id = b.student_id
               WHERE c.affiliate_id = ? ORDER BY c.id DESC""", (affiliate_id,)).fetchall()
    payout_rows = []
    if affiliate:
        payout_rows = db.execute("SELECT * FROM payouts WHERE affiliate_id = ? ORDER BY id DESC",
                             (affiliate_id,)).fetchall()
    return render_template("admin/affiliate_form.html", affiliate=affiliate, form=form, error=error,
                           networks=logic.MOMO_NETWORKS, history=history, payouts=payout_rows,
                           password_link=session.pop("password_link", None),
                           now=logic.iso(logic.utcnow()), base_url=_base_url())


@bp.route("/affiliates/<int:affiliate_id>/approval", methods=["POST"])
@admin_required
def affiliate_approval(affiliate_id):
    db = get_db()
    decision = request.form.get("decision")
    affiliate = db.execute("SELECT * FROM affiliates WHERE id = ?", (affiliate_id,)).fetchone()
    if affiliate is None:
        abort(404, "No such affiliate.")
    if decision == "approve":
        db.execute("UPDATE affiliates SET approval = 'approved', active = 1 WHERE id = ?", (affiliate_id,))
        flash(f"{affiliate['name']} approved. Let them know on WhatsApp that they can log in at "
              f"{_base_url()}/partner/login", "ok")
    elif decision == "reject":
        db.execute("UPDATE affiliates SET approval = 'rejected', active = 0 WHERE id = ?", (affiliate_id,))
        flash(f"{affiliate['name']}'s application was declined.", "ok")
    db.commit()
    return redirect(request.form.get("back") or url_for("admin.affiliates"))


@bp.route("/affiliates/<int:affiliate_id>/password-link", methods=["POST"])
@admin_required
def affiliate_password_link(affiliate_id):
    db = get_db()
    if not db.execute("SELECT 1 FROM affiliates WHERE id = ?", (affiliate_id,)).fetchone():
        abort(404, "No such affiliate.")
    token = logic.create_reset_token(db, affiliate_id)
    session["password_link"] = f"{_base_url()}{url_for('partner.set_password', token=token)}"
    flash("Password link created. Send it to the affiliate on WhatsApp; it works once and for 48 hours.", "ok")
    return redirect(url_for("admin.affiliate_form", affiliate_id=affiliate_id))


# Services

@bp.route("/services", methods=["GET", "POST"])
@admin_required
def services():
    db = get_db()
    if request.method == "POST":
        service_id = request.form.get("id", type=int)
        name = request.form.get("name", "").strip()
        try:
            if not name:
                raise logic.BookingError("Enter a service name.")
            price = logic.cedis_to_pesewas(request.form.get("price", ""))
            masters = _optional_price(request.form.get("price_masters", ""))
            phd = _optional_price(request.form.get("price_phd", ""))
            values = (name, request.form.get("description", "").strip(), price, masters, phd,
                      1 if request.form.get("part_pay") else 0,
                      1 if request.form.get("active") else 0, request.form.get("sort", 0, type=int))
            if service_id:
                db.execute("UPDATE services SET name = ?, description = ?, price_pesewas = ?,"
                           " price_masters_pesewas = ?, price_phd_pesewas = ?, part_pay = ?, active = ?, sort = ?"
                           " WHERE id = ?", values + (service_id,))
            else:
                db.execute("INSERT INTO services (name, description, price_pesewas, price_masters_pesewas,"
                           " price_phd_pesewas, part_pay, active, sort) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", values)
            db.commit()
            flash("Service saved.", "ok")
        except logic.BookingError as exc:
            flash(str(exc), "error")
        return redirect(url_for("admin.services"))
    rows = db.execute("SELECT * FROM services ORDER BY sort, id").fetchall()
    return render_template("admin/services.html", rows=rows, settings=logic.get_settings(db))


def _optional_price(text):
    """A blank level price means the same as the base price, stored as 0."""
    return logic.cedis_to_pesewas(text) if (text or "").strip() else 0


# Settings

SETTING_FIELDS = [
    ("first_rate", "Commission on a referred student's first booking (%)", 0, 50),
    ("repeat_rate", "Commission on that student's later bookings (%)", 0, 50),
    ("repeat_months", "Months after the first payment that later bookings still earn commission", 0, 60),
    ("hold_days", "Days to wait after a payment before its commission can be paid out", 0, 90),
    ("min_payout", "Minimum payout (GHS)", 0, 10000),
    ("payout_day", "Day of the month payouts are made", 1, 28),
    ("cookie_days", "Days a referral link is remembered on the student's phone or computer", 1, 365),
    ("referral_discount", "Discount for a referred student's first payment (%), 0 for none", 0, 50),
    ("approve_signups", "New affiliates need your approval before their link works (1 yes, 0 no)", 0, 1),
    ("auto_payouts", "Pay everyone due through Paystack automatically on payout day (1 yes, 0 no)", 0, 1),
    ("first_part_percent", "Share of the price paid up front on services paid in two parts (%)", 1, 100),
]


@bp.route("/settings", methods=["GET", "POST"])
@admin_required
def settings():
    db = get_db()
    if request.method == "POST":
        values = {}
        for key, label, low, high in SETTING_FIELDS:
            try:
                number = float(request.form.get(key, ""))
            except ValueError:
                flash(f"{label}: enter a number.", "error")
                return redirect(url_for("admin.settings"))
            if not low <= number <= high:
                flash(f"{label}: enter a number from {low} to {high}.", "error")
                return redirect(url_for("admin.settings"))
            values[key] = int(number) if number == int(number) else number
        logic.save_settings(db, values)
        flash("Settings saved. They apply to payments from now on; earlier commissions keep their rates.", "ok")
        return redirect(url_for("admin.settings"))
    return render_template("admin/settings.html", fields=SETTING_FIELDS, settings=logic.get_settings(db))


# CSV exports

def _csv(filename, header, rows):
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(header)
    writer.writerows(rows)
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={filename}"})


@bp.route("/export/payments.csv")
@admin_required
def export_payments():
    rows = get_db().execute(
        """SELECT p.paid_at, b.id, s.name, s.email, s.phone, p.description, p.amount_pesewas / 100.0,
                  p.discount_pesewas / 100.0, p.fee_pesewas / 100.0, p.status, p.reference, p.channel,
                  COALESCE(a.name, ''), COALESCE(c.amount_pesewas / 100.0, ''), COALESCE(c.status, '')
           FROM payments p JOIN bookings b ON b.id = p.booking_id JOIN students s ON s.id = b.student_id
           LEFT JOIN commissions c ON c.payment_id = p.id LEFT JOIN affiliates a ON a.id = c.affiliate_id
           WHERE p.status != 'pending' ORDER BY p.paid_at""").fetchall()
    return _csv("payments.csv",
                ["Paid at (UTC)", "Booking", "Student", "Email", "Phone", "Description", "Amount GHS",
                 "Discount GHS", "Paystack fee GHS", "Status", "Reference", "Channel", "Affiliate",
                 "Commission GHS", "Commission status"], rows)


@bp.route("/export/commissions.csv")
@admin_required
def export_commissions():
    rows = get_db().execute(
        """SELECT c.created_at, a.name, a.code, s.name, b.id, c.kind, c.base_pesewas / 100.0, c.rate,
                  c.amount_pesewas / 100.0, c.status, c.eligible_at, COALESCE(po.paid_at, ''),
                  COALESCE(po.momo_reference, '')
           FROM commissions c JOIN affiliates a ON a.id = c.affiliate_id
           JOIN payments p ON p.id = c.payment_id JOIN bookings b ON b.id = p.booking_id
           JOIN students s ON s.id = b.student_id LEFT JOIN payouts po ON po.id = c.payout_id
           ORDER BY c.id""").fetchall()
    return _csv("commissions.csv",
                ["Earned at (UTC)", "Affiliate", "Code", "Student", "Booking", "Type", "Net amount GHS",
                 "Rate %", "Commission GHS", "Status", "Payable from", "Paid out at", "MoMo reference"], rows)
