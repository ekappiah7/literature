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
