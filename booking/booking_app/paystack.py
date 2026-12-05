"""Minimal Paystack client: start a payment, verify it, check webhook signatures.

Docs: https://paystack.com/docs/api/transaction/
"""
import hashlib
import hmac

import requests
from flask import current_app

API = "https://api.paystack.co"


class PaystackError(Exception):
    pass


def _secret():
    secret = current_app.config.get("PAYSTACK_SECRET_KEY", "")
    if not secret:
        raise PaystackError("Online payment is not set up yet (PAYSTACK_SECRET_KEY is missing).")
    return secret


def _headers():
    return {"Authorization": f"Bearer {_secret()}", "Content-Type": "application/json"}


def initialize(email, amount_pesewas, reference, callback_url, metadata=None):
    """Start a transaction and return the Paystack checkout URL."""
    payload = {
        "email": email,
        "amount": int(amount_pesewas),
        "currency": "GHS",
        "reference": reference,
        "callback_url": callback_url,
        "metadata": metadata or {},
    }
    try:
        resp = requests.post(f"{API}/transaction/initialize", json=payload, headers=_headers(), timeout=20)
        body = resp.json()
    except (requests.RequestException, ValueError) as exc:
        raise PaystackError("Could not reach Paystack. Please try again.") from exc
    if not resp.ok or not body.get("status"):
        raise PaystackError(body.get("message") or "Paystack refused the payment request.")
    return body["data"]["authorization_url"]


def verify(reference):
    """Return Paystack's transaction data for a reference."""
    try:
        resp = requests.get(f"{API}/transaction/verify/{reference}", headers=_headers(), timeout=20)
        body = resp.json()
    except (requests.RequestException, ValueError) as exc:
        raise PaystackError("Could not reach Paystack to confirm the payment.") from exc
    if not resp.ok or not body.get("status"):
        raise PaystackError(body.get("message") or "Paystack could not confirm the payment.")
    return body["data"]


def valid_signature(raw_body, signature):
    """Paystack signs webhook bodies with HMAC SHA512 using the secret key."""
    secret = current_app.config.get("PAYSTACK_SECRET_KEY", "")
    if not secret or not signature:
        return False
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha512).hexdigest()
    return hmac.compare_digest(expected, signature)


# Transfers (affiliate payouts to mobile money)
# Docs: https://paystack.com/docs/transfers/
# Paystack's codes for Ghana mobile money networks. If Paystack ever changes them,
# GET /bank?currency=GHS&type=mobile_money lists the current ones.
MOMO_BANK_CODES = {
    "MTN MoMo": "MTN",
    "Telecel Cash": "VOD",
    "AirtelTigo Money": "ATL",
}


def _post(path, payload, failure):
    try:
        resp = requests.post(f"{API}{path}", json=payload, headers=_headers(), timeout=30)
        body = resp.json()
    except (requests.RequestException, ValueError) as exc:
        raise PaystackError("Could not reach Paystack. Please try again.") from exc
    if not resp.ok or not body.get("status"):
        raise PaystackError(body.get("message") or failure)
    return body["data"]


def create_momo_recipient(name, number, network):
    """Register a mobile money wallet with Paystack and return its recipient code."""
    code = MOMO_BANK_CODES.get(network)
    if not code:
        raise PaystackError(f"Paystack payouts are not set up for the network '{network}'.")
    data = _post("/transferrecipient", {
        "type": "mobile_money",
        "name": name,
        "account_number": number,
        "bank_code": code,
        "currency": "GHS",
    }, "Paystack could not register this mobile money number.")
    return data["recipient_code"]


def transfer(recipient_code, amount_pesewas, reference, reason):
    """Send money from the Paystack balance. Returns Paystack's transfer data.

    data["status"] is usually "pending" or "success". It is "otp" if the account
    still requires an OTP for transfers: turn that off in the Paystack dashboard.
    """
    return _post("/transfer", {
        "source": "balance",
        "amount": int(amount_pesewas),
        "recipient": recipient_code,
        "reference": reference,
        "reason": reason,
        "currency": "GHS",
    }, "Paystack refused the transfer.")
