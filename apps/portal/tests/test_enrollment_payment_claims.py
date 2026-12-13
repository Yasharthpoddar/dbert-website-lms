"""Exercise the manual payment ledger against disposable synthetic records."""

import sqlite3

import pytest

from services.enrollment_payment_claims import (
    PaymentClaimError,
    create_payment_claim_schema,
    migrate_enrollment_email_uniqueness,
    review_payment_claim,
    submit_payment_claim,
)


TIMESTAMP = "2026-01-01 01:02:03"
TRACK = "Data Analyst"


@pytest.fixture
def database():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE intern_accounts (
            id INTEGER PRIMARY KEY, name TEXT, email TEXT UNIQUE, phone TEXT, college TEXT,
            domain TEXT, password_hash TEXT, password_set INTEGER, is_active INTEGER,
            signup_stage INTEGER, created_at TEXT, updated_at TEXT
        );
        CREATE TABLE enrollments (
            id INTEGER PRIMARY KEY, intern_id INTEGER, timestamp TEXT, name TEXT,
            email TEXT UNIQUE, phone TEXT, college TEXT, domain TEXT,
            payment_status TEXT, product TEXT, amount INTEGER, amount_paid INTEGER,
            deposit_paid INTEGER, balance_paid INTEGER, utr TEXT, utr_number TEXT,
            joining_date TEXT, batch_label TEXT, submission_id TEXT, created_at TEXT, updated_at TEXT
        );
        CREATE TABLE applications (id INTEGER PRIMARY KEY, email TEXT, status TEXT, domain TEXT, updated_at TEXT);
    """)
    create_payment_claim_schema(conn)
    try:
        yield conn
    finally:
        conn.close()


def _claim(**overrides):
    data = {
        "submission_id": "claim-demo-deposit",
        "utr": "DEMO00000001",
        "email": "learner@example.test",
        "name": "Sample Student",
        "phone": "1111111111",
        "college": "Example College",
        "domain": TRACK,
        "payment_type": "deposit",
        "amount": 499,
    }
    return {**data, **overrides}


def _balance(**overrides):
    return _claim(**{
        "submission_id": "claim-demo-balance",
        "utr": "DEMO00000002",
        "payment_type": "balance",
        "amount": 1500,
        **overrides,
    })


def _submit(database, claim):
    with database:
        return submit_payment_claim(
            database, claim, TIMESTAMP, lambda text: TRACK if text == TRACK else None,
        )


def _verify(database, claim):
    with database:
        return review_payment_claim(
            database, claim["submission_id"], "verified", claim["amount"], "1", "Checked settlement", TIMESTAMP,
        )


def test_retried_claim_leaves_an_enrollment_untouched_until_verified(database):
    original, duplicate = _submit(database, _claim())
    assert duplicate is False
    retried, duplicate = _submit(database, _claim(submission_id="other-client-receipt"))
    assert duplicate is True
    assert retried["submission_id"] == original["submission_id"]
    assert retried["status"] == "pending"
    assert database.execute("SELECT COUNT(*) FROM enrollments").fetchone()[0] == 0
    assert database.execute("SELECT COUNT(*) FROM intern_accounts").fetchone()[0] == 0


def test_mismatched_reference_or_price_is_rejected(database):
    _submit(database, _claim())
    with pytest.raises(PaymentClaimError, match="different claim"):
        _submit(database, _claim(email="other@example.test"))
    with pytest.raises(PaymentClaimError, match="price"):
        _submit(database, _balance(amount=499))
    assert database.execute("SELECT COUNT(*) FROM enrollment_payment_claims").fetchone()[0] == 1


def test_verified_payments_credit_once_and_preserve_the_deposit(database):
    _submit(database, _balance())
    with pytest.raises(PaymentClaimError, match="Verify the enrollment deposit"):
        _verify(database, _balance())
    assert database.execute("SELECT status FROM enrollment_payment_claims").fetchone()[0] == "pending"

    _submit(database, _claim())
    assert _verify(database, _claim()) is True
    assert _verify(database, _balance()) is True
    assert _verify(database, _balance()) is False
    enrollment = database.execute(
        "SELECT amount_paid, deposit_paid, balance_paid, payment_status FROM enrollments"
    ).fetchone()
    assert tuple(enrollment) == (1999, 1, 1, "Accepted")
    assert database.execute("SELECT COUNT(*) FROM intern_accounts").fetchone()[0] == 1

    later_balance = _balance(submission_id="different-balance", utr="DEMO00000003")
    _submit(database, later_balance)
    with pytest.raises(PaymentClaimError, match="already credited"):
        _verify(database, later_balance)
    assert database.execute("SELECT amount_paid FROM enrollments").fetchone()[0] == 1999


def test_match_amount_before_review_and_reject_without_credit(database):
    _submit(database, _claim())
    with pytest.raises(PaymentClaimError, match="amount received"):
        with database:
            review_payment_claim(database, _claim()["submission_id"], "verified", 1, "1", "", TIMESTAMP)
    with database:
        assert review_payment_claim(
            database, _claim()["submission_id"], "rejected", None, "1", "No settlement", TIMESTAMP,
        ) is True
    with pytest.raises(PaymentClaimError, match="already been reviewed"):
        _verify(database, _claim())
    assert database.execute("SELECT COUNT(*) FROM enrollments").fetchone()[0] == 0


def test_existing_verified_reference_is_left_intact(database):
    database.execute("""
        INSERT INTO enrollments (email, payment_status, amount_paid, utr_number)
        VALUES (?, 'Accepted', 499, 'DEMO00000001')
    """, (_claim()["email"],))
    _submit(database, _claim())
    with pytest.raises(PaymentClaimError, match="already present"):
        _verify(database, _claim())
    assert database.execute("SELECT amount_paid FROM enrollments").fetchone()[0] == 499
    assert database.execute("SELECT status FROM enrollment_payment_claims").fetchone()[0] == "pending"
    assert database.execute("SELECT COUNT(*) FROM intern_accounts").fetchone()[0] == 0


def test_failed_ledger_write_rolls_back_claim_and_account(database):
    _submit(database, _claim())
    database.executescript("""
        CREATE TRIGGER stop_enrollment_write BEFORE INSERT ON enrollments
        BEGIN SELECT RAISE(ABORT, 'synthetic ledger failure'); END;
    """)
    with pytest.raises(sqlite3.IntegrityError, match="synthetic ledger failure"):
        _verify(database, _claim())
    assert database.execute("SELECT status FROM enrollment_payment_claims").fetchone()[0] == "pending"
    assert database.execute("SELECT COUNT(*) FROM intern_accounts").fetchone()[0] == 0


@pytest.mark.parametrize(("kind", "price"), [("launchpad", 7999), ("accelerate", 4999), ("paid_program", 1999)])
def test_full_program_verification_records_exact_entitlement(database, kind, price):
    claim = _claim(payment_type=kind, amount=price)
    with pytest.raises(PaymentClaimError, match="price"):
        _submit(database, {**claim, "amount": 499})
    _submit(database, claim)
    assert database.execute("SELECT COUNT(*) FROM intern_accounts").fetchone()[0] == 0
    assert _verify(database, claim) is True
    assert _verify(database, claim) is False
    row = database.execute("""
        SELECT e.product, e.amount, e.amount_paid, e.balance_paid, a.signup_stage
        FROM enrollments e JOIN intern_accounts a ON a.id=e.intern_id
    """).fetchone()
    assert tuple(row) == (kind, price, price, 1, 5)


def test_unreviewed_enrollment_flags_cannot_fund_a_verified_balance(database):
    email = _claim()["email"]
    database.execute("INSERT INTO intern_accounts(email, signup_stage) VALUES (?,3)", (email,))
    database.execute("""
        INSERT INTO enrollments (email, payment_status, product, amount, deposit_paid)
        VALUES (?, 'Pending Verification', 'free_deposit', 499, 1)
    """, (email,))
    _submit(database, _balance())
    with pytest.raises(PaymentClaimError, match="Verify the enrollment deposit"):
        _verify(database, _balance())
    row = database.execute("SELECT status FROM enrollment_payment_claims").fetchone()
    assert row[0] == "pending"


def test_discontinued_standalone_verification_fee_cannot_be_submitted(database):
    with pytest.raises(PaymentClaimError, match="price"):
        _submit(database, _claim(payment_type="verification_299", amount=299, cert_id="SYNTHETIC-A"))
    assert database.execute("SELECT COUNT(*) FROM enrollment_payment_claims").fetchone()[0] == 0


def test_legacy_claim_migration_preserves_pending_and_reviewed_receipts(database):
    sql = database.execute("""
        SELECT sql FROM sqlite_master WHERE name='enrollment_payment_claims' AND type='table'
    """).fetchone()[0]
    database.execute("DROP TABLE enrollment_payment_claims")
    database.execute(sql.replace(", 'paid_program', 'launchpad', 'accelerate'", ""))
    _submit(database, _claim())
    _verify(database, _claim())
    _submit(database, _balance())
    old_rows = database.execute("SELECT * FROM enrollment_payment_claims ORDER BY id").fetchall()
    create_payment_claim_schema(database)
    create_payment_claim_schema(database)
    assert database.execute("SELECT * FROM enrollment_payment_claims ORDER BY id").fetchall() == old_rows
    new_claim = _claim(submission_id="other-receipt", utr="DEMO00000003", payment_type="launchpad", amount=7999)
    assert _submit(database, new_claim)[0]["status"] == "pending"


def test_older_database_rejoin_preserves_history_and_foreign_keys():
    with sqlite3.connect(":memory:") as conn:
        conn.executescript("""
            PRAGMA foreign_keys=ON;
            CREATE TABLE enrollments (id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT NOT NULL UNIQUE, amount INTEGER);
            CREATE INDEX enrollment_amount_idx ON enrollments(amount);
            CREATE TABLE offer (enrollment_id INTEGER REFERENCES enrollments(id));
            INSERT INTO enrollments(id,email,amount) VALUES (61, 'returning@example.test', 1999);
            INSERT INTO offer VALUES (61);
        """)
        migrate_enrollment_email_uniqueness(conn)
        migrate_enrollment_email_uniqueness(conn)
        conn.execute("INSERT INTO enrollments(email,amount) VALUES ('returning@example.test',1999)")
        assert conn.execute("SELECT id FROM enrollments ORDER BY id").fetchall() == [(61,), (62,)]
        assert conn.execute("SELECT enrollment_id FROM offer").fetchall() == [(61,)]
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert conn.execute("SELECT name FROM sqlite_master WHERE name='enrollment_amount_idx'").fetchone()


def test_admin_claim_verification_cannot_reactivate_disabled_account(database):
    database.execute("INSERT INTO intern_accounts(email, is_active) VALUES (?,0)", (_claim()["email"],))
    _submit(database, _claim())
    with pytest.raises(PaymentClaimError, match="Reactivate"):
        _verify(database, _claim())
    assert database.execute("SELECT status FROM enrollment_payment_claims").fetchone()[0] == "pending"
    assert database.execute("SELECT is_active FROM intern_accounts").fetchone()[0] == 0
