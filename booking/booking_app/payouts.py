"""Automatic affiliate payouts through Paystack transfers to mobile money.

Flow: payable commissions are marked 'processing' under a new payout row before
Paystack is called, so a double click or a rerun cannot pay twice. Paystack then
reports the outcome by webhook (transfer.success, transfer.failed or
transfer.reversed). A failed transfer puts the commissions back to payable.
"""
import logging
import secrets

from . import logic, paystack
from .logic import BookingError, fmt_money, iso, utcnow

log = logging.getLogger(__name__)


def _payable(db, affiliate_id, now):
    return db.execute(
        "SELECT * FROM commissions WHERE affiliate_id = ? AND status = 'pending' AND eligible_at <= ?",
        (affiliate_id, iso(now)),
    ).fetchall()


def due_affiliates(db, now=None):
    """Approved, active affiliates whose payable total has reached the minimum."""
    now = now or utcnow()
    minimum = float(logic.get_settings(db)["min_payout"]) * 100
    return [a for a in logic.affiliate_balances(db, now=now)
            if a["active"] and a["approval"] == "approved" and a["payable"] > 0 and a["payable"] >= minimum]


def _recipient(db, affiliate):
    details = f"{affiliate['momo_network']}|{affiliate['momo_number']}|{affiliate['momo_name']}"
    if affiliate["recipient_code"] and affiliate["recipient_for"] == details:
        return affiliate["recipient_code"]
    if not affiliate["momo_number"] or not affiliate["momo_network"]:
        raise BookingError(f"{affiliate['name']} has no mobile money number or network on file.")
    code = paystack.create_momo_recipient(affiliate["momo_name"] or affiliate["name"],
                                          affiliate["momo_number"], affiliate["momo_network"])
    db.execute("UPDATE affiliates SET recipient_code = ?, recipient_for = ? WHERE id = ?",
               (code, details, affiliate["id"]))
    db.commit()
    return code


def pay_with_paystack(db, affiliate_id, business_name="JAKBRAIN Consult", now=None):
    """Send an affiliate everything payable. Returns (payout_id, total, status)."""
    now = now or utcnow()
    affiliate = db.execute("SELECT * FROM affiliates WHERE id = ?", (affiliate_id,)).fetchone()
    if affiliate is None:
        raise BookingError("No such affiliate.")
    rows = _payable(db, affiliate_id, now)
    total = sum(r["amount_pesewas"] for r in rows)
    minimum = int(float(logic.get_settings(db)["min_payout"]) * 100)
    if total <= 0:
        raise BookingError(f"There is nothing payable to {affiliate['name']} yet.")
    if total < minimum:
        raise BookingError(f"{affiliate['name']}'s payable total of {fmt_money(total)} is below the "
                           f"minimum payout of {fmt_money(minimum)}.")
    try:
        recipient = _recipient(db, affiliate)
    except paystack.PaystackError as exc:
        raise BookingError(f"{affiliate['name']}: {exc}") from exc

    cur = db.execute(
        "INSERT INTO payouts (affiliate_id, amount_pesewas, note, paid_at, method, status)"
        " VALUES (?, ?, 'Paystack transfer', ?, 'paystack', 'processing')",
        (affiliate_id, total, iso(now)),
    )
    payout_id = cur.lastrowid
    reference = f"PO{payout_id}-{secrets.token_hex(5).upper()}"
    db.execute("UPDATE payouts SET reference = ? WHERE id = ?", (reference, payout_id))
    claimed = 0
    for r in rows:
        claimed += db.execute(
            "UPDATE commissions SET status = 'processing', payout_id = ? WHERE id = ? AND status = 'pending'",
            (payout_id, r["id"])).rowcount
    if claimed != len(rows):  # another payout took some of them first
        db.rollback()
        raise BookingError("These commissions changed while paying. Refresh the page and try again.")
    db.commit()

    try:
        data = paystack.transfer(recipient, total, reference, f"{business_name} referral commission")
    except paystack.PaystackError as exc:
        _fail(db, payout_id, str(exc))
        raise BookingError(f"{affiliate['name']}: {exc}") from exc

    db.execute("UPDATE payouts SET transfer_code = ? WHERE id = ?", (data.get("transfer_code") or "", payout_id))
    db.commit()
    status = data.get("status")
    if status == "success":
        _succeed(db, payout_id, now)
    elif status == "otp":
        _fail(db, payout_id, "Paystack asked for an OTP. Turn off OTP for transfers in the Paystack dashboard.")
        raise BookingError("Paystack is asking for an OTP for each transfer. Turn this off in Paystack under "
                           "Settings, Preferences, Transfers, then try again.")
    elif status in ("failed", "reversed", "abandoned"):
        _fail(db, payout_id, f"Paystack reported the transfer as {status}.")
        raise BookingError(f"{affiliate['name']}: Paystack reported the transfer as {status}.")
    return payout_id, total, "paid" if status == "success" else "processing"


def _succeed(db, payout_id, now=None):
    db.execute("UPDATE payouts SET status = 'paid', paid_at = ? WHERE id = ? AND status != 'paid'",
               (iso(now or utcnow()), payout_id))
    db.execute("UPDATE commissions SET status = 'paid' WHERE payout_id = ? AND status = 'processing'", (payout_id,))
    db.commit()


def _fail(db, payout_id, reason):
    db.execute("UPDATE payouts SET status = 'failed', failure_reason = ? WHERE id = ?", (reason, payout_id))
    db.execute("UPDATE commissions SET status = 'pending', payout_id = NULL WHERE payout_id = ? AND status = 'processing'",
               (payout_id,))
    db.commit()


def handle_transfer_event(db, event, data):
    """Apply a Paystack transfer webhook. Returns True if it matched a payout."""
    payout = db.execute("SELECT * FROM payouts WHERE reference = ?", (data.get("reference") or "",)).fetchone()
    if payout is None:
        return False
    if event == "transfer.success":
        _succeed(db, payout["id"])
    elif event in ("transfer.failed", "transfer.reversed") and payout["status"] != "failed":
        _fail(db, payout["id"], f"Paystack reported the transfer as {event.split('.')[1]}.")
    return True


def pay_all_due(db, business_name="JAKBRAIN Consult", now=None):
    """Pay every affiliate who is due. Returns a list of (name, message) lines."""
    results = []
    for affiliate in due_affiliates(db, now):
        try:
            _pid, total, status = pay_with_paystack(db, affiliate["id"], business_name, now)
            results.append((affiliate["name"], f"{fmt_money(total)} sent ({status})."))
        except BookingError as exc:
            log.warning("Payout to %s failed: %s", affiliate["name"], exc)
            results.append((affiliate["name"], f"Not paid. {str(exc).split(": ", 1)[-1]}"))
    return results
