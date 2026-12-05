"""Business rules: referral attribution, payments, commissions and payouts.

Functions take a database connection so they can be tested without Flask.

Commission rules (rates and periods come from the settings table):
  * A student belongs to the first affiliate whose link they used, as long as
    they had not already paid before using it (first touch attribution).
  * An affiliate cannot earn on themselves (same email or phone number).
  * Every successful payment on the student's first paid booking earns
    first_rate %. Payments on later bookings earn repeat_rate % for
    repeat_months after the first payment, then nothing.
  * Commission is worked out on what was actually received: the amount paid
    minus the Paystack fee.
  * Commission becomes payable hold_days after the payment, unless the
    payment is refunded first. Payouts are made once the payable total
    reaches min_payout.
"""
import re
import secrets
from datetime import datetime, timedelta, timezone

from werkzeug.security import check_password_hash, generate_password_hash

PAYMENT_STATUSES = ("pending", "success", "refunded")
BOOKING_STATUSES = {
    "awaiting_payment": "Awaiting payment",
    "paid": "Paid, to schedule",
    "scheduled": "Scheduled",
    "in_progress": "In progress",
    "delivered": "Delivered",
    "cancelled": "Cancelled",
}
TIME_SLOTS = ["Morning (8am to 12pm)", "Afternoon (12pm to 4pm)", "Evening (4pm to 8pm)"]
MODES = ["Online (Zoom, Google Meet or WhatsApp call)", "In person"]
LEVELS = {"ug": "Diploma or bachelor's", "masters": "Master's", "phd": "PhD"}


def price_for(service, level):
    """Full price of a service at a level. A level price of 0 falls back to the base price."""
    base = service["price_pesewas"]
    if level == "masters":
        return service["price_masters_pesewas"] or base
    if level == "phd":
        return service["price_phd_pesewas"] or base
    return base


def first_part_amount(service, total, settings):
    """What is paid up front: the whole price, or the first part for services paid in two parts."""
    if not service["part_pay"]:
        return total
    percent = float(settings.get("first_part_percent", 50) or 50)
    percent = min(max(percent, 1), 100)
    return int(round(total * percent / 100))
MOMO_NETWORKS = ["MTN MoMo", "Telecel Cash", "AirtelTigo Money"]


class BookingError(Exception):
    pass


# Small helpers

def utcnow():
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(dt):
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def parse_iso(text):
    return datetime.fromisoformat(text)


def normalize_email(email):
    return (email or "").strip().lower()


def normalize_phone(phone):
    """Reduce Ghana numbers to 10 digits starting with 0 (0241234567)."""
    digits = re.sub(r"\D", "", phone or "")
    if digits.startswith("233") and len(digits) == 12:
        digits = "0" + digits[3:]
    elif len(digits) == 9 and not digits.startswith("0"):
        digits = "0" + digits
    return digits


def valid_email(email):
    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email or ""))


def cedis_to_pesewas(text):
    text = (text or "").replace(",", "").replace("GHS", "").strip()
    try:
        value = round(float(text) * 100)
    except ValueError as exc:
        raise BookingError("Enter an amount in cedis, for example 250 or 250.50.") from exc
    if value <= 0:
        raise BookingError("The amount must be more than zero.")
    return value


def fmt_money(pesewas):
    return f"GHS {(pesewas or 0) / 100:,.2f}"


def clean_code(code):
    return re.sub(r"[^A-Za-z0-9_-]", "", code or "")[:30]


def get_settings(db):
    rows = db.execute("SELECT key, value FROM settings").fetchall()
    raw = {r["key"]: r["value"] for r in rows}
    out = {}
    for key, value in raw.items():
        try:
            out[key] = float(value) if "." in value else int(value)
        except ValueError:
            out[key] = value
    return out


def save_settings(db, values):
    for key, value in values.items():
        db.execute("UPDATE settings SET value = ? WHERE key = ?", (str(value), key))
    db.commit()


# Affiliates

def affiliate_by_code(db, code):
    code = clean_code(code)
    if not code:
        return None
    return db.execute(
        "SELECT * FROM affiliates WHERE code = ? AND active = 1 AND approval = 'approved'", (code,)
    ).fetchone()


def suggest_code(db, name):
    base = re.sub(r"[^A-Z]", "", (name or "").split(" ")[0].upper())[:8] or "REF"
    while True:
        code = f"{base}{secrets.randbelow(90) + 10}"
        if not db.execute("SELECT 1 FROM affiliates WHERE code = ?", (code,)).fetchone():
            return code


def is_self_referral(affiliate, email, phone):
    if not affiliate:
        return False
    email = normalize_email(email)
    phone = normalize_phone(phone)
    if email and normalize_email(affiliate["email"]) == email:
        return True
    if phone and phone in {normalize_phone(affiliate["phone"]), normalize_phone(affiliate["momo_number"])}:
        return True
    return False


# Bookings and payments

def new_reference(payment_id):
    return f"TS{payment_id}-{secrets.token_hex(5).upper()}"


def create_booking(db, *, service_id, name, email, phone, institution, programme,
                   topic, notes, preferred_date, preferred_time, mode, ref_code, level="ug", now=None):
    """Create the student (if new), the booking and its first payment.

    Returns (booking_id, payment_row).
    """
    now = now or utcnow()
    email = normalize_email(email)
    name = (name or "").strip()
    if not name:
        raise BookingError("Please enter your full name.")
    if not valid_email(email):
        raise BookingError("Please enter a valid email address. Paystack sends your receipt there.")
    if len(normalize_phone(phone)) < 10:
        raise BookingError("Please enter a valid phone number, ideally your WhatsApp number.")
    service = db.execute(
        "SELECT * FROM services WHERE id = ? AND active = 1", (service_id,)
    ).fetchone()
    if not service:
        raise BookingError("Please choose a service.")
    if level not in LEVELS:
        raise BookingError("Please choose your level of study.")

    settings = get_settings(db)
    affiliate = affiliate_by_code(db, ref_code)
    if affiliate and is_self_referral(affiliate, email, phone):
        affiliate = None

    student = db.execute("SELECT * FROM students WHERE email = ?", (email,)).fetchone()
    if student is None:
        cur = db.execute(
            "INSERT INTO students (email, name, phone, institution, programme, referred_by, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (email, name, phone.strip(), institution.strip(), programme.strip(),
             affiliate["id"] if affiliate else None, iso(now)),
        )
        student_id = cur.lastrowid
        referred_by = affiliate["id"] if affiliate else None
        first_paid_at = None
    else:
        student_id = student["id"]
        referred_by = student["referred_by"]
        first_paid_at = student["first_paid_at"]
        # A student who has never paid can still be attributed to the first link they use.
        if referred_by is None and first_paid_at is None and affiliate:
            referred_by = affiliate["id"]
        db.execute(
            "UPDATE students SET name = ?, phone = ?, institution = ?, programme = ?, referred_by = ?"
            " WHERE id = ?",
            (name, phone.strip(), institution.strip() or student["institution"],
             programme.strip() or student["programme"], referred_by, student_id),
        )

    if referred_by is not None:
        owner = db.execute("SELECT * FROM affiliates WHERE id = ?", (referred_by,)).fetchone()
        if (not owner or not owner["active"] or owner["approval"] != "approved"
                or is_self_referral(owner, email, phone)):
            referred_by = None

    cur = db.execute(
        "INSERT INTO bookings (student_id, service_id, service_name, affiliate_id, ref_code_used,"
        " preferred_date, preferred_time, mode, topic, notes, created_at, level, price_pesewas)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (student_id, service["id"], service["name"], referred_by, clean_code(ref_code),
         preferred_date, preferred_time, mode, topic.strip(), notes.strip(), iso(now),
         level, price_for(service, level)),
    )
    booking_id = cur.lastrowid

    total = price_for(service, level)
    amount = first_part_amount(service, total, settings)
    description = f"{service['name']} ({LEVELS[level]})"
    if amount < total:
        description += f", first part ({fmt_money(amount)} of {fmt_money(total)})"
    discount = 0
    rate = float(settings.get("referral_discount", 0) or 0)
    if referred_by is not None and first_paid_at is None and rate > 0:
        discount = int(amount * rate / 100)
    payment = add_payment(db, booking_id, amount - discount, description, discount=discount, now=now)
    db.commit()
    return booking_id, payment


def add_payment(db, booking_id, amount_pesewas, description, discount=0, now=None):
    now = now or utcnow()
    cur = db.execute(
        "INSERT INTO payments (booking_id, token, description, amount_pesewas, discount_pesewas, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (booking_id, secrets.token_urlsafe(16), description.strip(), amount_pesewas, discount, iso(now)),
    )
    return db.execute("SELECT * FROM payments WHERE id = ?", (cur.lastrowid,)).fetchone()


def booking_totals(db, booking):
    """Price, what is paid, what is already requested but unpaid, and what is left to request.
    Referral discounts count towards the price, because they were taken off what the student paid."""
    rows = db.execute("SELECT status, amount_pesewas, discount_pesewas FROM payments WHERE booking_id = ?",
                      (booking["id"],)).fetchall()
    paid = sum(r["amount_pesewas"] + r["discount_pesewas"] for r in rows if r["status"] == "success")
    requested = sum(r["amount_pesewas"] + r["discount_pesewas"] for r in rows if r["status"] == "pending")
    price = booking["price_pesewas"] or 0
    return {"price": price, "paid": paid, "requested": requested,
            "balance": max(price - paid - requested, 0)}


def request_balance(db, booking, now=None):
    """Create a payment link for whatever is left of the booking's price."""
    totals = booking_totals(db, booking)
    if totals["balance"] <= 0:
        raise BookingError("Nothing is left to request on this booking.")
    level = LEVELS.get(booking["level"], "")
    description = f"{booking['service_name']}{f' ({level})' if level else ''}, balance"
    payment = add_payment(db, booking["id"], totals["balance"], description, now=now)
    db.commit()
    return payment


def new_attempt(db, payment_id, now=None):
    """Each trip to Paystack needs its own reference."""
    now = now or utcnow()
    reference = new_reference(payment_id)
    db.execute(
        "INSERT INTO payment_attempts (reference, payment_id, created_at) VALUES (?, ?, ?)",
        (reference, payment_id, iso(now)),
    )
    db.commit()
    return reference


def payment_by_reference(db, reference):
    return db.execute(
        "SELECT p.* FROM payment_attempts a JOIN payments p ON p.id = a.payment_id WHERE a.reference = ?",
        (reference,),
    ).fetchone()


def confirm_payment(db, reference, data, now=None):
    """Record a successful Paystack transaction. Safe to call more than once.

    `data` is Paystack's transaction object (from verify or the webhook).
    Returns the payment row, or raises BookingError if it does not match.
    """
    payment = payment_by_reference(db, reference)
    if payment is None:
        raise BookingError("We could not find this payment.")
    if payment["status"] == "success":
        return payment
    if payment["status"] != "pending":
        raise BookingError("This payment is no longer open.")
    if data.get("status") != "success":
        raise BookingError("The payment was not completed.")
    if data.get("currency") != "GHS" or int(data.get("amount", 0)) != payment["amount_pesewas"]:
        raise BookingError("The amount paid does not match the amount due. Please contact us.")

    paid_at = now or utcnow()
    fee = int(data.get("fees") or 0)
    cur = db.execute(
        "UPDATE payments SET status = 'success', reference = ?, fee_pesewas = ?, channel = ?, paid_at = ?"
        " WHERE id = ? AND status = 'pending'",
        (reference, fee, data.get("channel") or "", iso(paid_at), payment["id"]),
    )
    if cur.rowcount == 0:  # confirmed by another request in the meantime
        db.commit()
        return db.execute("SELECT * FROM payments WHERE id = ?", (payment["id"],)).fetchone()

    booking = db.execute("SELECT * FROM bookings WHERE id = ?", (payment["booking_id"],)).fetchone()
    if booking["status"] == "awaiting_payment":
        db.execute("UPDATE bookings SET status = 'paid' WHERE id = ?", (booking["id"],))
    student = db.execute("SELECT * FROM students WHERE id = ?", (booking["student_id"],)).fetchone()
    if student["first_paid_at"] is None:
        db.execute(
            "UPDATE students SET first_paid_at = ?, first_booking_id = ? WHERE id = ?",
            (iso(paid_at), booking["id"], student["id"]),
        )
        student = db.execute("SELECT * FROM students WHERE id = ?", (student["id"],)).fetchone()

    payment = db.execute("SELECT * FROM payments WHERE id = ?", (payment["id"],)).fetchone()
    _create_commission(db, payment, booking, student, paid_at)
    db.commit()
    return payment


def _create_commission(db, payment, booking, student, paid_at):
    if booking["affiliate_id"] is None:
        return
    affiliate = db.execute("SELECT * FROM affiliates WHERE id = ?", (booking["affiliate_id"],)).fetchone()
    if not affiliate or not affiliate["active"]:
        return
    settings = get_settings(db)
    if booking["id"] == student["first_booking_id"]:
        kind, rate = "first", float(settings["first_rate"])
    else:
        window_end = parse_iso(student["first_paid_at"]) + timedelta(days=30 * int(settings["repeat_months"]))
        if paid_at > window_end:
            return
        kind, rate = "repeat", float(settings["repeat_rate"])
    base = max(payment["amount_pesewas"] - payment["fee_pesewas"], 0)
    amount = int(base * rate / 100)
    if amount <= 0:
        return
    eligible_at = paid_at + timedelta(days=int(settings["hold_days"]))
    db.execute(
        "INSERT OR IGNORE INTO commissions (payment_id, affiliate_id, kind, base_pesewas, rate,"
        " amount_pesewas, eligible_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (payment["id"], affiliate["id"], kind, base, rate, amount, iso(eligible_at), iso(paid_at)),
    )


def refund_payment(db, payment_id):
    """Mark a payment refunded and cancel its commission if not yet paid out.

    The money itself is refunded in the Paystack dashboard.
    Returns a message for the admin.
    """
    payment = db.execute("SELECT * FROM payments WHERE id = ?", (payment_id,)).fetchone()
    if payment is None or payment["status"] != "success":
        raise BookingError("Only a successful payment can be marked as refunded.")
    db.execute("UPDATE payments SET status = 'refunded' WHERE id = ?", (payment_id,))
    commission = db.execute("SELECT * FROM commissions WHERE payment_id = ?", (payment_id,)).fetchone()
    message = "Payment marked as refunded. Remember to refund the money in your Paystack dashboard."
    if commission:
        if commission["status"] == "pending":
            db.execute("UPDATE commissions SET status = 'void' WHERE id = ?", (commission["id"],))
            message += " Its commission has been cancelled."
        elif commission["status"] in ("paid", "processing"):
            message += (f" Its commission of {fmt_money(commission['amount_pesewas'])} was already paid"
                        " out, so agree with the affiliate how to settle it.")
    db.commit()
    return message


# Commission balances and payouts

def affiliate_balances(db, now=None, affiliate_id=None):
    """Per affiliate: payable now, on hold, paid so far, plus counts."""
    now_s = iso(now or utcnow())
    rows = db.execute(
        """
        SELECT a.*,
          COALESCE(SUM(CASE WHEN c.status = 'pending' AND c.eligible_at <= :now THEN c.amount_pesewas END), 0) AS payable,
          COALESCE(SUM(CASE WHEN c.status = 'pending' AND c.eligible_at > :now THEN c.amount_pesewas END), 0) AS on_hold,
          COALESCE(SUM(CASE WHEN c.status = 'processing' THEN c.amount_pesewas END), 0) AS processing,
          COALESCE(SUM(CASE WHEN c.status = 'paid' THEN c.amount_pesewas END), 0) AS paid_out,
          (SELECT COUNT(*) FROM students s WHERE s.referred_by = a.id) AS students_referred,
          (SELECT COUNT(*) FROM students s WHERE s.referred_by = a.id AND s.first_paid_at IS NOT NULL) AS students_paid
        FROM affiliates a LEFT JOIN commissions c ON c.affiliate_id = a.id
        WHERE (:aid IS NULL OR a.id = :aid)
        GROUP BY a.id ORDER BY a.approval = 'pending' DESC, payable DESC, a.name
        """,
        {"now": now_s, "aid": affiliate_id},
    ).fetchall()
    return rows


def record_payout(db, affiliate_id, momo_reference, note="", now=None):
    now = now or utcnow()
    settings = get_settings(db)
    rows = db.execute(
        "SELECT * FROM commissions WHERE affiliate_id = ? AND status = 'pending' AND eligible_at <= ?",
        (affiliate_id, iso(now)),
    ).fetchall()
    total = sum(r["amount_pesewas"] for r in rows)
    if total <= 0:
        raise BookingError("There is nothing payable to this affiliate yet.")
    if total < float(settings["min_payout"]) * 100:
        raise BookingError(f"The payable total of {fmt_money(total)} is below the minimum payout "
                           f"of {fmt_money(int(float(settings['min_payout']) * 100))}.")
    if not (momo_reference or "").strip():
        raise BookingError("Enter the MoMo transaction ID so there is a record of the payout.")
    cur = db.execute(
        "INSERT INTO payouts (affiliate_id, amount_pesewas, momo_reference, note, paid_at, method, status)"
        " VALUES (?, ?, ?, ?, ?, 'manual', 'paid')",
        (affiliate_id, total, momo_reference.strip(), note.strip(), iso(now)),
    )
    payout_id = cur.lastrowid
    db.executemany(
        "UPDATE commissions SET status = 'paid', payout_id = ? WHERE id = ?",
        [(payout_id, r["id"]) for r in rows],
    )
    db.commit()
    return payout_id, total


# Affiliate accounts (stage two)

def _min_password(password):
    if len(password or "") < 8:
        raise BookingError("Choose a password of at least 8 characters.")


def register_affiliate(db, *, name, email, phone, momo_number, momo_network, momo_name,
                       institution, how_share, password, now=None):
    """Self sign-up. Returns the new affiliate row."""
    now = now or utcnow()
    name = (name or "").strip()
    email = normalize_email(email)
    if not name:
        raise BookingError("Please enter your full name.")
    if not valid_email(email):
        raise BookingError("Please enter a valid email address. You will use it to log in.")
    if len(normalize_phone(phone)) < 10:
        raise BookingError("Please enter a valid phone number.")
    if len(normalize_phone(momo_number)) < 10:
        raise BookingError("Please enter the mobile money number you want to be paid on.")
    if momo_network not in MOMO_NETWORKS:
        raise BookingError("Please choose your mobile money network.")
    if not (momo_name or "").strip():
        raise BookingError("Please enter the name registered on your mobile money wallet.")
    _min_password(password)
    if db.execute("SELECT 1 FROM affiliates WHERE email = ?", (email,)).fetchone():
        raise BookingError("An affiliate account already uses this email address. Log in instead.")
    settings = get_settings(db)
    needs_approval = int(settings.get("approve_signups", 1)) == 1
    cur = db.execute(
        """INSERT INTO affiliates (name, email, phone, momo_number, momo_network, momo_name, code,
           active, approval, institution, how_share, password_hash, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (name, email, phone.strip(), normalize_phone(momo_number), momo_network, momo_name.strip(),
         suggest_code(db, name), 0 if needs_approval else 1,
         "pending" if needs_approval else "approved", (institution or "").strip(),
         (how_share or "").strip(), generate_password_hash(password), iso(now)),
    )
    db.commit()
    return db.execute("SELECT * FROM affiliates WHERE id = ?", (cur.lastrowid,)).fetchone()


def authenticate_affiliate(db, email, password):
    affiliate = db.execute("SELECT * FROM affiliates WHERE email = ?", (normalize_email(email),)).fetchone()
    if not affiliate or not affiliate["password_hash"] or \
            not check_password_hash(affiliate["password_hash"], password or ""):
        raise BookingError("That email and password do not match.")
    if affiliate["approval"] == "pending":
        raise BookingError("Your application is still being reviewed. We will message you on WhatsApp once it is approved.")
    if affiliate["approval"] == "rejected":
        raise BookingError("This affiliate account was not approved. Please contact us if you think this is a mistake.")
    return affiliate


def create_reset_token(db, affiliate_id, now=None, hours=48):
    now = now or utcnow()
    token = secrets.token_urlsafe(24)
    db.execute("UPDATE affiliates SET reset_token = ?, reset_expires = ? WHERE id = ?",
               (token, iso(now + timedelta(hours=hours)), affiliate_id))
    db.commit()
    return token


def affiliate_by_reset_token(db, token, now=None):
    if not token:
        return None
    affiliate = db.execute("SELECT * FROM affiliates WHERE reset_token = ?", (token,)).fetchone()
    if not affiliate or not affiliate["reset_expires"] or affiliate["reset_expires"] < iso(now or utcnow()):
        return None
    return affiliate


def set_password(db, affiliate_id, password):
    _min_password(password)
    db.execute("UPDATE affiliates SET password_hash = ?, reset_token = NULL, reset_expires = NULL WHERE id = ?",
               (generate_password_hash(password), affiliate_id))
    db.commit()


def update_affiliate_profile(db, affiliate_id, *, phone, momo_number, momo_network, momo_name):
    if len(normalize_phone(phone)) < 10:
        raise BookingError("Please enter a valid phone number.")
    if len(normalize_phone(momo_number)) < 10:
        raise BookingError("Please enter a valid mobile money number.")
    if momo_network not in MOMO_NETWORKS:
        raise BookingError("Please choose your mobile money network.")
    if not (momo_name or "").strip():
        raise BookingError("Please enter the name registered on your mobile money wallet.")
    db.execute("UPDATE affiliates SET phone = ?, momo_number = ?, momo_network = ?, momo_name = ? WHERE id = ?",
               (phone.strip(), normalize_phone(momo_number), momo_network, momo_name.strip(), affiliate_id))
    db.commit()


def initials(name):
    parts = [p for p in (name or "").split() if p]
    return " ".join(p[0].upper() + "." for p in parts[:3]) or "Student"


def affiliate_activity(db, affiliate_id):
    """What an affiliate may see: no student names or research details, only initials."""
    commissions = db.execute(
        """SELECT c.*, p.paid_at, s.name AS student_name FROM commissions c
           JOIN payments p ON p.id = c.payment_id JOIN bookings b ON b.id = p.booking_id
           JOIN students s ON s.id = b.student_id
           WHERE c.affiliate_id = ? ORDER BY c.id DESC""", (affiliate_id,)).fetchall()
    payouts = db.execute(
        "SELECT * FROM payouts WHERE affiliate_id = ? ORDER BY id DESC", (affiliate_id,)).fetchall()
    return commissions, payouts
