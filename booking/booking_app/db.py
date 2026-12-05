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
    "approve_signups": "1",      # 1: new affiliates wait for approval, 0: approved at once
    "auto_payouts": "0",         # 1: the daily payout task pays everyone due through Paystack
}

# Starting services, matching the Thesis Support flyer. Prices are placeholders:
# change them in Admin, Services.
DEFAULT_SERVICES = [
    ("Topic and proposal",
     "One-on-one sessions to sharpen your topic, problem statement, objectives and "
     "proposal structure, so you can defend every choice.", 30000),
    ("Literature review",
     "How to search, organise and synthesise the literature, with feedback on your "
     "draft review and referencing.", 35000),
    ("Methodology and design",
     "Study design, sampling, sample size, data collection tools and ethics, explained "
     "and checked against your objectives.", 40000),
    ("Data analysis",
     "We plan and run your analysis together in SPSS, Stata or R, so you can explain "
     "every result at your defence.", 60000),
    ("Results and discussion",
     "Feedback on presenting your findings in tables and figures and discussing them "
     "against the literature.", 40000),
    ("Editing and defence preparation",
     "Language and APA 7 checks with tracked comments, then a mock defence with likely "
     "questions and feedback.", 35000),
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


# Columns added after stage one. Existing databases gain them on start-up.
MIGRATIONS = {
    "affiliates": [
        ("approval", "TEXT NOT NULL DEFAULT 'approved'"),   # approved, pending, rejected
        ("institution", "TEXT NOT NULL DEFAULT ''"),
        ("how_share", "TEXT NOT NULL DEFAULT ''"),
        ("password_hash", "TEXT NOT NULL DEFAULT ''"),
        ("reset_token", "TEXT"),
        ("reset_expires", "TEXT"),
        ("recipient_code", "TEXT NOT NULL DEFAULT ''"),     # Paystack transfer recipient
        ("recipient_for", "TEXT NOT NULL DEFAULT ''"),      # MoMo details the recipient was made for
    ],
    "payouts": [
        ("method", "TEXT NOT NULL DEFAULT 'manual'"),       # manual, paystack
        ("status", "TEXT NOT NULL DEFAULT 'paid'"),         # paid, processing, failed
        ("reference", "TEXT"),
        ("transfer_code", "TEXT NOT NULL DEFAULT ''"),
        ("failure_reason", "TEXT NOT NULL DEFAULT ''"),
    ],
}


def migrate(conn):
    for table, columns in MIGRATIONS.items():
        have = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
        for name, definition in columns:
            if name not in have:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_affiliates_email ON affiliates(email)")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_payouts_reference ON payouts(reference)")


def init_db(path, now):
    conn = connect(path)
    try:
        conn.executescript(SCHEMA)
        migrate(conn)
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
