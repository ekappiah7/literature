"""Affiliate portal: sign up, log in, see earnings, update payout details."""
import time
from functools import wraps
from urllib.parse import quote

from flask import (Blueprint, current_app, flash, g, redirect, render_template,
                   request, session, url_for)

from . import logic
from .db import get_db

bp = Blueprint("partner", __name__, url_prefix="/partner")


def _base_url():
    return current_app.config["BASE_URL"] or request.host_url.rstrip("/")


def partner_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        affiliate_id = session.get("affiliate_id")
        affiliate = None
        if affiliate_id:
            affiliate = get_db().execute("SELECT * FROM affiliates WHERE id = ?", (affiliate_id,)).fetchone()
        if not affiliate or affiliate["approval"] != "approved":
            session.pop("affiliate_id", None)
            return redirect(url_for("partner.login"))
        g.affiliate = affiliate
        return view(*args, **kwargs)
    return wrapped


@bp.route("/join", methods=["GET", "POST"])
def join():
    db = get_db()
    settings = logic.get_settings(db)
    form = request.form if request.method == "POST" else {}
    error = None
    if request.method == "POST":
        if not request.form.get("agree"):
            error = "Please confirm that you agree to the affiliate terms."
        elif request.form.get("password") != request.form.get("password2"):
            error = "The two passwords do not match."
        else:
            try:
                affiliate = logic.register_affiliate(
                    db,
                    name=request.form.get("name", ""), email=request.form.get("email", ""),
                    phone=request.form.get("phone", ""), momo_number=request.form.get("momo_number", ""),
                    momo_network=request.form.get("momo_network", ""), momo_name=request.form.get("momo_name", ""),
                    institution=request.form.get("institution", ""), how_share=request.form.get("how_share", ""),
                    password=request.form.get("password", ""))
            except logic.BookingError as exc:
                error = str(exc)
            else:
                if affiliate["approval"] == "approved":
                    session["affiliate_id"] = affiliate["id"]
                    flash("Welcome. Your referral link is ready below.", "ok")
                    return redirect(url_for("partner.dashboard"))
                return render_template("partner/pending.html", affiliate=affiliate)
    return render_template("partner/join.html", form=form, error=error, settings=settings,
                           networks=logic.MOMO_NETWORKS)


@bp.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        try:
            affiliate = logic.authenticate_affiliate(get_db(), request.form.get("email", ""),
                                                     request.form.get("password", ""))
        except logic.BookingError as exc:
            time.sleep(1)
            error = str(exc)
        else:
            admin = session.get("admin")
            session.clear()
            if admin:
                session["admin"] = admin
            session["affiliate_id"] = affiliate["id"]
            session.permanent = True
            return redirect(url_for("partner.dashboard"))
    return render_template("partner/login.html", error=error, email=request.form.get("email", ""))


@bp.route("/logout", methods=["POST"])
def logout():
    session.pop("affiliate_id", None)
    return redirect(url_for("partner.login"))


@bp.route("/forgot")
def forgot():
    return render_template("partner/forgot.html")


@bp.route("/set-password/<token>", methods=["GET", "POST"])
def set_password(token):
    db = get_db()
    affiliate = logic.affiliate_by_reset_token(db, token)
    if affiliate is None:
        return render_template("partner/forgot.html", expired=True)
    error = None
    if request.method == "POST":
        if request.form.get("password") != request.form.get("password2"):
            error = "The two passwords do not match."
        else:
            try:
                logic.set_password(db, affiliate["id"], request.form.get("password", ""))
            except logic.BookingError as exc:
                error = str(exc)
            else:
                flash("Password saved. You can now log in.", "ok")
                return redirect(url_for("partner.login"))
    return render_template("partner/set_password.html", affiliate=affiliate, error=error)


@bp.route("/")
@partner_required
def dashboard():
    db = get_db()
    affiliate = g.affiliate
    settings = logic.get_settings(db)
    balance = logic.affiliate_balances(db, affiliate_id=affiliate["id"])[0]
    commissions, payouts = logic.affiliate_activity(db, affiliate["id"])
    link = f"{_base_url()}/r/{affiliate['code']}"
    message = (f"Working on your thesis or project? {current_app.config['BUSINESS_NAME']} offers one-on-one "
               f"support from proposal to defence, so you understand every chapter you submit. "
               f"Book here: {link}")
    return render_template("partner/dashboard.html", affiliate=affiliate, balance=balance, settings=settings,
                           commissions=commissions, payouts=payouts, link=link,
                           share_url="https://wa.me/?text=" + quote(message), share_text=message,
                           now=logic.iso(logic.utcnow()), initials=logic.initials)


@bp.route("/profile", methods=["GET", "POST"])
@partner_required
def profile():
    db = get_db()
    affiliate = g.affiliate
    error = None
    if request.method == "POST":
        try:
            if request.form.get("action") == "password":
                if not logic.authenticate_affiliate(db, affiliate["email"], request.form.get("current", "")):
                    raise logic.BookingError("Your current password is not correct.")
                if request.form.get("password") != request.form.get("password2"):
                    raise logic.BookingError("The two new passwords do not match.")
                logic.set_password(db, affiliate["id"], request.form.get("password", ""))
                flash("Password changed.", "ok")
            else:
                logic.update_affiliate_profile(
                    db, affiliate["id"], phone=request.form.get("phone", ""),
                    momo_number=request.form.get("momo_number", ""),
                    momo_network=request.form.get("momo_network", ""),
                    momo_name=request.form.get("momo_name", ""))
                flash("Payout details saved.", "ok")
            return redirect(url_for("partner.profile"))
        except logic.BookingError as exc:
            error = str(exc)
            if "do not match" in error and "email" in error:
                error = "Your current password is not correct."
    return render_template("partner/profile.html", affiliate=affiliate, error=error, networks=logic.MOMO_NETWORKS)
