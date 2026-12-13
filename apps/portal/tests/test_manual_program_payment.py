"""Exercise the LMS screenshot checkout and its staff review endpoints."""

from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from threading import Barrier

import pytest

import app as portal
from tests.conftest import seed_intern


@pytest.fixture
def learner(app_client, monkeypatch, tmp_path):
    client, db_path = app_client
    email = "manual-checkout@example.test"
    seed_intern(db_path, email=email, status=portal.STATUS_SELECTED)
    client.set_cookie(portal.AUTH_COOKIE, portal.create_session(email, "intern"))
    with client.session_transaction() as session:
        session["_csrf"] = "offline-form-token"
    monkeypatch.setitem(portal.app.config, "UPLOAD_FOLDER", str(tmp_path))
    for notification in (
        "send_status_update_email", "send_enrollment_acceptance_dossier_email",
        "send_paid_payment_rejected_email", "send_push_notification", "send_enrollment_confirmation_email",
    ):
        monkeypatch.setattr(portal, notification, lambda *args, **kwargs: None)
    return client, email


HEADERS = {"X-CSRF-Token": "offline-form-token"}


def receipt():
    image = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + bytes(50)
    return BytesIO(image), "receipt.png"


def submit_receipt(client, program="fellowship", utr="345612340987"):
    return client.post("/paid/enroll", headers=HEADERS, data={
        "joining_date": portal.get_selectable_mondays()[-1],
        "program_name": program,
        "utr": utr,
        "payment_screenshot": receipt(),
    })


@pytest.mark.parametrize("program,price", [
    ("fellowship", 1999), ("launchpad", 7999), ("accelerate", 4999),
])
def test_manual_receipt_only_grants_credit_after_authorized_review(learner, program, price):
    client, email = learner
    submitted = submit_receipt(client, program)
    assert submitted.status_code == 200, submitted.data
    assert submitted.json["amount"] == price
    with portal.get_db() as db:
        state = portal.get_intern_flow_state(db, email)
        row = state["enr"]
        assert state["stage_num"] == 4 and not state["is_accepted"]
        assert not state["has_paid_balance"] and not state["has_paid_deposit"]
        assert row["amount"] == price and row["payment_status"] == "Pending Verification"
        assert (row["amount_paid"], row["deposit_paid"], row["balance_paid"]) == (0, 0, 0)
    assert not portal.is_enrolled_or_accepted(email)
    assert client.get("/portal/offer/print").location == "/portal/offer"

    endpoint = "/admin/enrollment/review"
    action = {"enrollment_id": row["id"], "action": "accept"}
    assert client.post(endpoint, json=action, headers=HEADERS).status_code == 401
    with client.session_transaction() as session:
        session.update(admin_id=1, role="admin")
    result = client.post(endpoint, json=action, headers=HEADERS)
    assert result.status_code == 200, result.data
    with portal.get_db() as db:
        state = portal.get_intern_flow_state(db, email)
        assert state["stage_num"] == 5 and state["is_accepted"]
        assert state["has_paid_balance"] and state["has_paid_deposit"]
        assert state["enr"]["amount_paid"] == price
        assert state["enr"]["balance_paid"] == state["enr"]["deposit_paid"] == 1
    assert portal.is_enrolled_or_accepted(email)


def test_rejected_proof_does_not_verify_the_offer_or_unlock_courses(learner):
    client, email = learner
    assert submit_receipt(client).status_code == 200
    with portal.get_db() as db:
        claim = portal.get_intern_flow_state(db, email)["enr"]
    with client.session_transaction() as session:
        session.update(admin_id=1, role="admin")
    denied = client.post("/admin/enrollment/review", headers=HEADERS, json={
        "enrollment_id": claim["id"], "action": "reject", "note": "Receipt does not match.",
    })
    assert denied.status_code == 200
    with portal.get_db() as db:
        state = portal.get_intern_flow_state(db, email)
        assert state["stage_num"] == 3 and state["can_upload_payment"]
        assert not state["is_accepted"] and not state["has_paid_balance"]
        assert portal.get_or_create_offer_letter(email, db)["caution_deposit_status"] != "VERIFIED"
    assert not portal.is_enrolled_or_accepted(email)


def test_existing_verified_deposit_is_preserved_by_both_receipt_forms(learner):
    client, email = learner
    joining = portal.get_selectable_mondays()[-1]
    with portal.get_db() as db:
        db.execute("""
            INSERT INTO enrollments (email, domain, joining_date, payment_status, product,
                                     amount, amount_paid, deposit_paid, balance_paid, utr)
            VALUES (?, 'AI Agent Development', ?, 'Accepted', 'free_deposit', 499, 499, 1, 0, '000012345678')
        """, (email, joining))
    assert submit_receipt(client).status_code == 409
    response = client.post("/enroll", headers=HEADERS, data={
        "domain": "Python Automation", "joining_date": joining, "utr": "678912345678",
    })
    assert response.status_code == 409
    with portal.get_db() as db:
        ledger = db.execute("""
            SELECT domain, payment_status, amount_paid, balance_paid, utr FROM enrollments WHERE email=?
        """, (email,)).fetchall()
        assert [tuple(record) for record in ledger] == [
            ("AI Agent Development", "Accepted", 499, 0, "000012345678")
        ]


def test_under_review_can_choose_direct_program_but_not_selection_deposit(learner):
    client, email = learner
    with portal.get_db() as db:
        db.execute("UPDATE applications SET status=? WHERE email=?", (portal.STATUS_UNDER_REVIEW, email))
    for path in ("/enroll", "/intern/save-wizard-step"):
        response = client.post(path, headers=HEADERS, data={
            "step_key": "payment_screenshot", "joining_date": portal.get_selectable_mondays()[-1],
            "payment_screenshot": receipt(), "utr": "345612340987",
        })
        assert response.status_code == 403
    with portal.get_db() as db:
        assert not db.execute("SELECT 1 FROM enrollments WHERE email=?", (email,)).fetchone()
    assert submit_receipt(client).status_code == 200


def test_verified_utr_cannot_be_replayed_by_another_learner(learner):
    client, email = learner
    utr = "000012345678"
    with portal.get_db() as db:
        db.execute("""
            INSERT INTO enrollments(email, utr_number, payment_status, amount, amount_paid)
            VALUES ('other@example.test', ?, 'Verified', 499, 499)
        """, (utr,))
    for path in ("/enroll", "/intern/save-wizard-step", "/paid/enroll"):
        response = client.post(path, headers=HEADERS, data={
            "step_key": "payment_screenshot", "joining_date": portal.get_selectable_mondays()[-1],
            "payment_screenshot": receipt(), "utr": utr,
        })
        assert response.status_code == 409, response.data
    with portal.get_db() as db:
        assert not db.execute("SELECT 1 FROM enrollments WHERE email=?", (email,)).fetchone()


@pytest.mark.parametrize("path", ["/enroll", "/intern/save-wizard-step"])
def test_deposit_replacing_rejected_full_receipt_only_credits_deposit(learner, path):
    client, email = learner
    assert submit_receipt(client, "launchpad").status_code == 200
    with portal.get_db() as db:
        db.execute("UPDATE enrollments SET payment_status='Rejected' WHERE email=?", (email,))
    response = client.post(path, headers=HEADERS, data={
        "step_key": "payment_screenshot", "joining_date": portal.get_selectable_mondays()[-1],
        "payment_screenshot": receipt(), "utr": "678912345678", "program_name": "launchpad",
    })
    assert response.status_code == 200, response.data
    with portal.get_db() as db:
        state = portal.get_intern_flow_state(db, email)
        assert state["stage_num"] == 4 and not state["has_paid_deposit"]
        row = state["enr"]
        assert row["product"] == "free_deposit" and row["amount"] == 499
        assert row["utr"] == row["utr_number"] == "678912345678"
    with client.session_transaction() as session:
        session.update(admin_id=1, role="admin")
    result = client.post("/admin/enrollment/review", headers=HEADERS, json={
        "enrollment_id": row["id"], "action": "accept",
    })
    assert result.status_code == 200, result.data
    with portal.get_db() as db:
        state = portal.get_intern_flow_state(db, email)
        assert state["has_paid_deposit"] and not state["has_paid_balance"]
        assert state["enr"]["amount_paid"] == 499 and state["balance_due"] == 1500


def test_lms_and_website_cannot_reserve_one_reference_for_two_people(learner, monkeypatch):
    _, email = learner
    token = portal.create_session(email, "intern")
    monkeypatch.setenv("INTERNAL_SYNC_SECRET", "offline-cross-channel")
    utr = "789123456789"
    start = Barrier(2, timeout=15)

    def submit(channel):
        with portal.app.test_client() as client:
            if channel == "portal":
                client.set_cookie(portal.AUTH_COOKIE, token)
                with client.session_transaction() as session:
                    session["_csrf"] = "offline-form-token"
                start.wait()
                return submit_receipt(client, utr=utr).status_code
            start.wait()
            return client.post("/api/internal/enrollment-sync",
                               headers={"X-DBERT-Internal-Secret": "offline-cross-channel"},
                               json={"name": "Another learner", "email": "other@example.test",
                                     "submission_id": "web-receipt-1", "utr": utr,
                                     "amount": 1999, "payment_type": "paid_program",
                                     "domain": "AI Agent Development"}).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(submit, ("portal", "website")))
    assert statuses in ([200, 409], [409, 201])
    with portal.get_db() as db:
        rows = db.execute("""
            SELECT email, payment_status FROM enrollments WHERE utr_number=?
            UNION ALL SELECT email, status FROM enrollment_payment_claims WHERE utr_number=?
        """, (utr, utr)).fetchall()
        assert [tuple(row) for row in rows] == (
            [(email, "Pending Verification")] if statuses[0] == 200 else [("other@example.test", "pending")]
        )
