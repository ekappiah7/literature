"""Thesis support booking site with affiliate referrals."""
import os
import secrets
from pathlib import Path

from flask import Flask, abort, request, session

from . import db as dbmod
from . import logic

REF_COOKIE = "ts_ref"


def _ordinal(n):
    n = int(n)
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY", ""),
        ADMIN_PASSWORD=os.environ.get("ADMIN_PASSWORD", ""),
        PAYSTACK_SECRET_KEY=os.environ.get("PAYSTACK_SECRET_KEY", ""),
        BASE_URL=os.environ.get("BASE_URL", "").rstrip("/"),
        BUSINESS_NAME=os.environ.get("BUSINESS_NAME", "Thesis Support Services"),
        CONTACT_PHONE=os.environ.get("CONTACT_PHONE", ""),
        CONTACT_EMAIL=os.environ.get("CONTACT_EMAIL", ""),
        DATABASE_PATH=os.environ.get("DATABASE_PATH", os.path.join(app.instance_path, "booking.db")),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("BASE_URL", "").startswith("https://"),
    )
    if test_config:
        app.config.update(test_config)
    if not app.config["SECRET_KEY"]:
        # Works for a quick local try; sessions reset on restart. Set SECRET_KEY in production.
        app.config["SECRET_KEY"] = secrets.token_hex(32)

    dbmod.init_db(app.config["DATABASE_PATH"], logic.utcnow())
    app.teardown_appcontext(dbmod.close_db)

    def csrf_token():
        if "_csrf" not in session:
            session["_csrf"] = secrets.token_urlsafe(24)
        return session["_csrf"]

    @app.before_request
    def check_csrf():
        if request.method == "POST" and request.endpoint != "public.paystack_webhook":
            sent = request.form.get("_csrf", "")
            if not sent or not secrets.compare_digest(sent, session.get("_csrf", "")):
                abort(400, "Your form expired. Please go back, refresh the page and try again.")

    @app.context_processor
    def inject():
        return {
            "csrf_token": csrf_token,
            "business_name": app.config["BUSINESS_NAME"],
            "contact_phone": app.config["CONTACT_PHONE"],
            "contact_email": app.config["CONTACT_EMAIL"],
            "is_admin": session.get("admin") is True,
        }

    app.jinja_env.filters["money"] = logic.fmt_money
    app.jinja_env.filters["day"] = lambda s: (s or "")[:10]
    app.jinja_env.filters["when"] = lambda s: (s or "")[:16].replace("T", " ")
    app.jinja_env.filters["wa"] = lambda phone: "233" + logic.normalize_phone(phone)[1:]
    app.jinja_env.filters["ordinal"] = _ordinal
    app.jinja_env.globals["BOOKING_STATUSES"] = logic.BOOKING_STATUSES

    from .admin import bp as admin_bp
    from .public import bp as public_bp

    app.register_blueprint(public_bp)
    app.register_blueprint(admin_bp)

    @app.errorhandler(400)
    @app.errorhandler(404)
    def handle_error(err):
        from flask import render_template
        return render_template("error.html", message=err.description, code=err.code), err.code

    return app
