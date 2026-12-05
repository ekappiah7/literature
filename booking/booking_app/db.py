"""SQLite storage for bookings, payments, affiliates and commissions.

All money is stored as whole pesewas (GHS 1.00 = 100 pesewas), the unit
Paystack uses. All times are stored as UTC ISO strings.
"""
import sqlite3

from flask import current_app, g

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS services (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    price_pesewas INTEGER NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    sort INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS affiliates (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    momo_number TEXT NOT NULL DEFAULT '',
    momo_network TEXT NOT NULL DEFAULT '',
    momo_name TEXT NOT NULL DEFAULT '',
    code TEXT NOT NULL UNIQUE COLLATE NOCASE,
    active INTEGER NOT NULL DEFAULT 1,
    clicks INTEGER NOT NULL DEFAULT 0,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    phone TEXT NOT NULL DEFAULT '',
    institution TEXT NOT NULL DEFAULT '',
    programme TEXT NOT NULL DEFAULT '',
    referred_by INTEGER REFERENCES affiliates(id),
    first_booking_id INTEGER,
    first_paid_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER PRIMARY KEY,
    student_id INTEGER NOT NULL REFERENCES students(id),
    service_id INTEGER NOT NULL REFERENCES services(id),
    service_name TEXT NOT NULL,
    affiliate_id INTEGER REFERENCES affiliates(id),
    ref_code_used TEXT NOT NULL DEFAULT '',
    preferred_date TEXT NOT NULL DEFAULT '',
    preferred_time TEXT NOT NULL DEFAULT '',
    mode TEXT NOT NULL DEFAULT '',
    topic TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'awaiting_payment',
    admin_notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY,
    booking_id INTEGER NOT NULL REFERENCES bookings(id),
    token TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL,
    amount_pesewas INTEGER NOT NULL,
    discount_pesewas INTEGER NOT NULL DEFAULT 0,
    fee_pesewas INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'pending',
    reference TEXT,
    channel TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    paid_at TEXT
);

CREATE TABLE IF NOT EXISTS payment_attempts (
    reference TEXT PRIMARY KEY,
    payment_id INTEGER NOT NULL REFERENCES payments(id),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS payouts (
    id INTEGER PRIMARY KEY,
    affiliate_id INTEGER NOT NULL REFERENCES affiliates(id),
    amount_pesewas INTEGER NOT NULL,
    momo_reference TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    paid_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS commissions (
    id INTEGER PRIMARY KEY,
    payment_id INTEGER NOT NULL UNIQUE REFERENCES payments(id),
    affiliate_id INTEGER NOT NULL REFERENCES affiliates(id),
    kind TEXT NOT NULL,
    base_pesewas INTEGER NOT NULL,
    rate REAL NOT NULL,
    amount_pesewas INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    eligible_at TEXT NOT NULL,
    payout_id INTEGER REFERENCES payouts(id),
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_bookings_student ON bookings(student_id);
CREATE INDEX IF NOT EXISTS idx_payments_booking ON payments(booking_id);
CREATE INDEX IF NOT EXISTS idx_commissions_affiliate ON commissions(affiliate_id);
"""

DEFAULT_SETTINGS = {
    "first_rate": "10",          # % commission on a referred student's first booking
    "repeat_rate": "5",          # % commission on that student's later bookings
    "repeat_months": "12",       # later bookings earn commission for this long
    "hold_days": "14",           # days after payment before commission can be paid out
    "min_payout": "50",          # GHS, smallest payout
    "payout_day": "5",           # day of the month payouts are made
    "cookie_days": "60",         # how long a referral link is remembered
    "referral_discount": "0",    # % off a referred student's first payment
}

# Placeholder services. Change names, descriptions and prices in Admin, Services.
DEFAULT_SERVICES = [
    ("Topic and proposal coaching",
     "One to one session to sharpen your research topic, problem statement, "
     "objectives and proposal structure. About 60 minutes.", 30000),
    ("Methodology and research design consultation",
     "Guidance on study design, sampling, sample size, data collection tools "
     "and ethics. About 60 minutes.", 40000),
    ("Data analysis guidance (SPSS, Stata or R)",
     "We work through your analysis plan and run it together, so you can "
     "explain every result at your defence. Up to two sessions.", 60000),
    ("Results and discussion feedback",
     "Written comments on your results and discussion chapters, with a "
     "follow up session to go through them.", 40000),
    ("Proofreading and APA 7 formatting check (one chapter)",
     "Language, consistency, tables, figures, citations and references "
     "checked against APA 7, with tracked comments.", 25000),
    ("Defence preparation (mock defence)",
     "A mock defence with likely questions and feedback on your slides and "
     "answers. About 90 minutes.", 30000),
]


def connect(path):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_db():
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE_PATH"])
    return g.db


def close_db(_exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db(path, now):
    conn = connect(path)
    try:
        conn.executescript(SCHEMA)
        for key, value in DEFAULT_SETTINGS.items():
            conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (key, value))
        if conn.execute("SELECT COUNT(*) FROM services").fetchone()[0] == 0:
            for i, (name, desc, price) in enumerate(DEFAULT_SERVICES):
                conn.execute(
                    "INSERT INTO services (name, description, price_pesewas, sort) VALUES (?, ?, ?, ?)",
                    (name, desc, price, i),
                )
        conn.commit()
    finally:
        conn.close()
