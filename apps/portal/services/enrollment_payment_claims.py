"""Persist manual UPI claims separately from verified enrollment payments."""

from datetime import date, timedelta
import re
import secrets

from werkzeug.security import generate_password_hash


PAYMENT_AMOUNTS = {
    "deposit": 499, "balance": 1500, "paid_program": 1999,
    "launchpad": 7999, "accelerate": 4999,
}
_VERIFIED_STATUSES = ("Accepted", "Verified", "Approved")
_PAYMENT_TYPE_CHECK = "CHECK (payment_type IN (" + ", ".join(f"'{key}'" for key in PAYMENT_AMOUNTS) + "))"
CLAIM_STATUSES = ("pending", "verified", "rejected")
ENROLLMENT_PAYMENT_COLUMNS = (
    ("intern_id", "INTEGER"),
    ("utr", "TEXT"),
    ("amount_paid", "INTEGER DEFAULT 0"),
    ("utr_number", "TEXT"),
    ("deposit_paid", "INTEGER DEFAULT 0"),
    ("balance_paid", "INTEGER DEFAULT 0"),
    ("submission_id", "TEXT"),
)


class PaymentClaimError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def migrate_enrollment_email_uniqueness(conn):
    """Older enrollment tables allowed only one cohort per learner email."""
    if getattr(conn, "dialect", "") == "postgres":
        # Only remove the former single-email constraint. Composite, primary
        # and application-specific indexes remain untouched.
        constraint = conn.execute("""
            SELECT c.conname FROM pg_constraint c JOIN pg_attribute a
              ON a.attrelid=c.conrelid AND a.attname='email'
            WHERE c.conrelid='enrollments'::regclass AND c.contype='u'
              AND c.conkey=ARRAY[a.attnum] AND c.conname='enrollments_email_key'
        """).fetchone()
        if constraint:
            conn.execute("ALTER TABLE enrollments DROP CONSTRAINT enrollments_email_key")
        return
    query = "SELECT sql FROM sqlite_master WHERE type='table' AND name='enrollments'"
    row = conn.execute(query).fetchone()
    legacy = re.compile(r"\b(email\s+TEXT\s+NOT\s+NULL)\s+UNIQUE\b", re.I)
    if not row or not legacy.search(row[0]):
        return

    # SQLite requires rebuilding the table to change its inline UNIQUE
    # constraint. Keep every column, row id, sequence, index and trigger.
    foreign_keys = conn.execute("PRAGMA foreign_keys").fetchone()[0]
    legacy_alter = conn.execute("PRAGMA legacy_alter_table").fetchone()[0]
    conn.execute("PRAGMA foreign_keys=OFF")
    conn.execute("PRAGMA legacy_alter_table=ON")
    try:
        conn.execute("BEGIN IMMEDIATE")
        ddl = conn.execute(query).fetchone()[0]
        if legacy.search(ddl):
            schema = conn.execute("""
                SELECT sql FROM sqlite_master WHERE tbl_name='enrollments'
                AND type IN ('index','trigger') AND sql IS NOT NULL
            """).fetchall()
            sequence = conn.execute("SELECT seq FROM sqlite_sequence WHERE name='enrollments'").fetchone()
            columns = ddl[ddl.index("("):]
            new_ddl = "CREATE TABLE enrollments_with_cohorts " + legacy.sub(r"\1", columns, count=1)
            conn.execute(new_ddl)
            conn.execute("INSERT INTO enrollments_with_cohorts SELECT * FROM enrollments")
            conn.execute("DROP TABLE enrollments")
            conn.execute("ALTER TABLE enrollments_with_cohorts RENAME TO enrollments")
            for obj in schema:
                conn.execute(obj[0])
            if sequence:
                conn.execute("UPDATE sqlite_sequence SET seq=MAX(seq, ?) WHERE name='enrollments'", (sequence[0],))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.execute(f"PRAGMA legacy_alter_table={int(legacy_alter)}")
        conn.execute(f"PRAGMA foreign_keys={int(foreign_keys)}")


def create_payment_claim_schema(conn):
    table_sql = f"""
        CREATE TABLE IF NOT EXISTS enrollment_payment_claims (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            submission_id TEXT NOT NULL UNIQUE,
            utr_number TEXT NOT NULL UNIQUE,
            email TEXT NOT NULL,
            full_name TEXT NOT NULL,
            phone TEXT NOT NULL,
            college TEXT NOT NULL,
            domain TEXT NOT NULL,
            certificate_reference TEXT,
            intern_reference TEXT,
            submission_note TEXT,
            payment_type TEXT NOT NULL {_PAYMENT_TYPE_CHECK},
            amount INTEGER NOT NULL CHECK (amount > 0),
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending', 'verified', 'rejected')),
            submitted_at TEXT NOT NULL,
            reviewed_at TEXT,
            reviewer_id TEXT,
            review_note TEXT
        )
    """
    conn.execute(table_sql)
    if getattr(conn, "dialect", "") == "postgres":
        check = conn.execute("""
            SELECT pg_get_constraintdef(oid) FROM pg_constraint
            WHERE conrelid='enrollment_payment_claims'::regclass
              AND conname='enrollment_payment_claims_payment_type_check'
        """).fetchone()
        if check and "launchpad" not in check[0]:
            conn.execute("ALTER TABLE enrollment_payment_claims DROP CONSTRAINT enrollment_payment_claims_payment_type_check")
            conn.execute("ALTER TABLE enrollment_payment_claims ADD CONSTRAINT enrollment_payment_claims_payment_type_check " + _PAYMENT_TYPE_CHECK)
    else:
        original = conn.execute("""
            SELECT sql FROM sqlite_master WHERE type='table' AND name='enrollment_payment_claims'
        """).fetchone()[0]
        if "launchpad" not in original:
            # SQLite cannot alter a CHECK constraint. The columns and primary keys
            # stay identical, including already-reviewed receipts and their audit trail.
            conn.execute("SAVEPOINT expand_claim_types")
            try:
                conn.execute("ALTER TABLE enrollment_payment_claims RENAME TO enrollment_payment_claims_v1")
                conn.execute(table_sql)
                conn.execute("INSERT INTO enrollment_payment_claims SELECT * FROM enrollment_payment_claims_v1")
                conn.execute("DROP TABLE enrollment_payment_claims_v1")
            except Exception:
                conn.execute("ROLLBACK TO SAVEPOINT expand_claim_types")
                raise
            finally:
                conn.execute("RELEASE SAVEPOINT expand_claim_types")
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_payment_claim_status_submitted
        ON enrollment_payment_claims (status, submitted_at, id)
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_payment_claim_email
        ON enrollment_payment_claims (email, submitted_at, id)
    """)


def _field(data, *keys, limit):
    for key in keys:
        value = data.get(key)
        if value is not None:
            if not isinstance(value, str):
                raise PaymentClaimError(f"{keys[0]} must be text.")
            value = value.strip()
            if len(value) > limit:
                raise PaymentClaimError(f"{keys[0]} is too long.")
            if value:
                return value
    return ""


def lock_receipt_intake(conn, email, utr):
    """Serialize the website and LMS receipt checks until the caller commits."""
    if getattr(conn, "dialect", "") == "postgres":
        # Rows may not exist yet. Always acquire the two key types in this order.
        conn.execute("SELECT pg_advisory_xact_lock(hashtext('receipt-owner'), hashtext(?))",
                     (email.strip().lower(),)).fetchone()
        if utr:
            conn.execute("SELECT pg_advisory_xact_lock(hashtext('receipt-utr'), hashtext(?))",
                         (utr.upper(),)).fetchone()
    elif not getattr(conn, "raw_connection", conn).in_transaction:
        conn.execute("BEGIN IMMEDIATE")


def submit_payment_claim(conn, data, now, normalize_domain):
    """Insert a claim or return the existing receipt for an equivalent retry."""
    if not isinstance(data, dict):
        raise PaymentClaimError("Send a JSON payment claim.")
    email = _field(data, "email", limit=254).lower()
    if "*" in email or "\u2022" in email or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise PaymentClaimError("A valid email address is required.")
    utr = _field(data, "utr", "utrNumber", "utr_number", limit=64).upper()
    if not re.fullmatch(r"[A-Z0-9]{6,64}", utr):
        raise PaymentClaimError("Enter a valid UPI transaction reference.")
    submission_id = _field(data, "submission_id", "id", limit=80)
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{5,79}", submission_id):
        raise PaymentClaimError("A valid submission reference is required.")
    payment_type = _field(data, "payment_type", limit=16).lower()
    amount = PAYMENT_AMOUNTS.get(payment_type)
    requested_amount = data.get("amount")
    if amount is None or type(requested_amount) is not int or requested_amount != amount:
        raise PaymentClaimError("The submission does not match the enrollment price.")
    domain = normalize_domain(_field(data, "domain", "track", limit=100))
    if not domain:
        raise PaymentClaimError("Select a valid enrollment track.")
    full_name = _field(data, "name", "fullName", limit=120)
    phone = _field(data, "phone", limit=32)
    if phone and not re.fullmatch(r"[+()0-9. \-]{7,32}", phone):
        raise PaymentClaimError("Supply an unmasked contact number.")
    college = _field(data, "college", limit=160)
    certificate_reference = _field(data, "cert_id", limit=80)
    intern_reference = _field(data, "intern_reference", limit=80)
    submission_note = _field(data, "remarks", limit=400)
    if data.get("rejoin") is True and "REJOIN" not in submission_note.upper():
        submission_note = ("[REJOIN_NEW_COHORT] " + submission_note).strip()
    if not full_name:
        raise PaymentClaimError("A full name is required.")

    lock_receipt_intake(conn, email, utr)
    if conn.execute("""
        SELECT 1 FROM enrollments WHERE (UPPER(utr)=? OR UPPER(utr_number)=?)
          AND payment_status IN ('Pending Verification','Pending','Submitted','Under Review')
        LIMIT 1
    """, (utr, utr)).fetchone():
        raise PaymentClaimError("This reference is already awaiting review in the portal.", 409)

    inserted = conn.execute("""
        INSERT INTO enrollment_payment_claims
        (submission_id, utr_number, email, full_name, phone, college, domain,
         certificate_reference, intern_reference, submission_note, payment_type, amount, submitted_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT DO NOTHING
    """, (
        submission_id, utr, email, full_name, phone, college, domain or "", certificate_reference,
        intern_reference, submission_note, payment_type, amount, now,
    ))
    exact_id = conn.execute("""
        SELECT * FROM enrollment_payment_claims WHERE submission_id=?
    """, (submission_id,)).fetchone()
    row = exact_id or conn.execute("""
        SELECT * FROM enrollment_payment_claims WHERE utr_number=?
    """, (utr,)).fetchone()
    if row is None or (
        row["utr_number"], row["email"], row["payment_type"], row["amount"], row["domain"], row["certificate_reference"] or ""
    ) != (utr, email, payment_type, amount, domain or "", certificate_reference):
        raise PaymentClaimError("This payment reference is already associated with a different claim.", 409)
    return row, inserted.rowcount != 1


def review_payment_claim(conn, submission_id, decision, verified_amount, actor_id, note, now, *, tenure_expired=None, enroll_courses=None):
    """Persist an admin decision and apply a newly verified payment atomically."""
    if decision not in ("verified", "rejected"):
        raise PaymentClaimError("Select Verify or Reject.")
    if len(note) > 400 or (decision == "rejected" and not note):
        raise PaymentClaimError("Provide a review note of up to 400 characters.")
    claim = conn.execute("""
        SELECT * FROM enrollment_payment_claims WHERE submission_id=?
    """, (submission_id,)).fetchone()
    if claim is None:
        raise PaymentClaimError("Payment submission not found.", 404)
    if claim["status"] == decision:
        return False
    if claim["status"] != "pending":
        raise PaymentClaimError("This submission has already been reviewed.", 409)
    if decision == "verified" and verified_amount != claim["amount"]:
        raise PaymentClaimError("The amount received must match the amount shown.")

    reviewed = conn.execute("""
        UPDATE enrollment_payment_claims
        SET status=?, reviewed_at=?, reviewer_id=?, review_note=?
        WHERE id=? AND status='pending'
    """, (decision, now, actor_id, note, claim["id"]))
    if reviewed.rowcount != 1:
        raise PaymentClaimError("Another reviewer already processed this submission. Refresh the queue.", 409)
    if decision == "verified":
        _credit_verified_claim(conn, claim, now, tenure_expired, enroll_courses)
    return True


def _credit_verified_claim(conn, claim, now, tenure_expired, enroll_courses):
    email = claim["email"]
    kind = claim["payment_type"]
    is_balance = kind == "balance"
    existing_reference = conn.execute("""
        SELECT id FROM enrollments
        WHERE payment_status IN ('Accepted', 'Verified', 'Approved')
          AND (UPPER(utr_number)=? OR UPPER(utr)=? OR submission_id=?)
        LIMIT 1
    """, (claim["utr_number"], claim["utr_number"], claim["submission_id"])).fetchone()
    if existing_reference:
        raise PaymentClaimError("This reference is already present in the verified enrollment ledger.", 409)

    row_lock = " FOR UPDATE" if getattr(conn, "dialect", "") == "postgres" else ""
    account_sql = "SELECT * FROM intern_accounts WHERE LOWER(email)=? ORDER BY id LIMIT 1" + row_lock
    account = conn.execute(account_sql, (email,)).fetchone()
    if account and account["is_active"] == 0:
        raise PaymentClaimError("Reactivate the learner account before approving this claim.", 409)
    if not account and not is_balance:
        conn.execute("""
            INSERT INTO intern_accounts
            (name, email, phone, college, domain, password_hash, password_set,
             is_active, signup_stage, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 0, 1, 3, ?, ?) ON CONFLICT(email) DO NOTHING
        """, (claim["full_name"], email, claim["phone"], claim["college"], claim["domain"],
              generate_password_hash(secrets.token_urlsafe(24)), now, now))
        account = conn.execute(account_sql, (email,)).fetchone()

    enrollment = conn.execute(
        "SELECT * FROM enrollments WHERE LOWER(email)=? ORDER BY id DESC LIMIT 1" + row_lock, (email,)
    ).fetchone()
    verified = enrollment and enrollment["payment_status"] in _VERIFIED_STATUSES
    paid = (enrollment["amount_paid"] or enrollment["amount"] or 0) if verified else 0
    fellowship_deposit = bool(verified and enrollment["product"] in (None, "", "free_deposit", "paid_program")
                              and (enrollment["deposit_paid"] or paid >= PAYMENT_AMOUNTS["deposit"]))
    rejoin = bool(verified and account and tenure_expired and tenure_expired(conn, account["id"], email))
    if is_balance and not (account and fellowship_deposit):
        raise PaymentClaimError("Verify the enrollment deposit before approving the balance.", 409)
    if verified and not rejoin:
        if not is_balance or enrollment["balance_paid"] or paid >= PAYMENT_AMOUNTS["paid_program"]:
            raise PaymentClaimError("This part of the enrollment is already credited. Check the settlement ledger.", 409)

    full = kind != "deposit"
    product = {"deposit": "free_deposit", "balance": "paid_program"}.get(kind, kind)
    # A returning fellow may transfer the one verified deposit to the next
    # cohort. Its former balance is never counted toward the new payment.
    total = claim["amount"] + (PAYMENT_AMOUNTS["deposit"] if is_balance else 0)
    new_enrollment = not enrollment or rejoin
    domain = claim["domain"] if new_enrollment else enrollment["domain"] or claim["domain"]
    next_stage = max(account["signup_stage"] or 0, 5 if full else 3)
    conn.execute("""
        UPDATE intern_accounts SET signup_stage=?, domain=?, is_active=1,
            phone=COALESCE(NULLIF(phone,''), ?), college=COALESCE(NULLIF(college,''), ?), updated_at=?
        WHERE id=?
    """, (next_stage, domain, claim["phone"], claim["college"], now, account["id"]))
    if new_enrollment:
        today = date.fromisoformat(now[:10])
        joining = today + timedelta(days=(7 - today.weekday()) % 7 or 7)
        batch = f"{joining.day} {joining:%b %Y} Batch"
        conn.execute("""
            INSERT INTO enrollments
            (intern_id, timestamp, name, email, phone, college, domain, joining_date, batch_label,
             payment_status, product, amount, amount_paid, deposit_paid, balance_paid, utr, utr_number,
             submission_id, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Accepted', ?, ?, ?, 1, ?, ?, ?, ?, ?, ?)
        """, (account["id"], now, claim["full_name"], email, claim["phone"] or account["phone"],
              claim["college"] or account["college"], domain, joining.isoformat(), batch, product, total,
              total, int(full), claim["utr_number"], claim["utr_number"], claim["submission_id"], now, now))
    else:
        conn.execute("""
            UPDATE enrollments SET intern_id=?, payment_status='Accepted', domain=?, product=?,
                amount=?, amount_paid=?, deposit_paid=1, balance_paid=?, utr=?, utr_number=?,
                submission_id=?, updated_at=? WHERE id=?
        """, (account["id"], domain, product, total, total, int(full), claim["utr_number"],
              claim["utr_number"], claim["submission_id"], now, enrollment["id"]))
    application = conn.execute("""
        SELECT id FROM applications WHERE LOWER(email)=?
        ORDER BY CASE WHEN domain=? THEN 0 ELSE 1 END, id DESC LIMIT 1
    """, (email, domain)).fetchone()
    if application:
        conn.execute("UPDATE applications SET status='Accepted', domain=?, updated_at=? WHERE id=?",
                     (domain, now, application["id"]))
    if enroll_courses:
        enroll_courses(conn, account["id"], domain, email=email, commit=False)
