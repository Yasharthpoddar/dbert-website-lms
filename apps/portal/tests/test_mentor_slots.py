import os
import sys
import unittest
from unittest.mock import patch
from pathlib import Path
from datetime import datetime, timedelta

import pytest

# Add portal root to sys.path
PORTAL_DIR = Path(__file__).resolve().parent.parent
if str(PORTAL_DIR) not in sys.path:
    sys.path.insert(0, str(PORTAL_DIR))

os.environ["TESTING"] = "1"
os.environ["DATABASE_URL"] = ""

from app import app, get_db, create_session


@pytest.mark.usefixtures("local_portal_database")
class TestMentorSlots(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()
        with self.client.session_transaction() as session:
            session["_csrf"] = "mentor-booking-test"
        self.client.environ_base["HTTP_X_CSRF_TOKEN"] = "mentor-booking-test"

        with get_db() as conn:
            conn.execute("DELETE FROM mentor_session_bookings WHERE intern_id IN (9101, 9102)")
            conn.execute("DELETE FROM attendance WHERE intern_id IN (9101, 9102)")
            conn.execute("DELETE FROM notifications WHERE intern_id IN (9101, 9102)")
            conn.execute("DELETE FROM intern_offer_letters WHERE intern_id IN (9101, 9102)")
            conn.execute("DELETE FROM course_enrollments WHERE intern_id IN (9101, 9102)")
            conn.execute("DELETE FROM enrollments WHERE id IN (9101, 9102)")
            conn.execute("DELETE FROM intern_accounts WHERE id IN (9101, 9102)")
            conn.execute("DELETE FROM user_sessions WHERE email LIKE '%@test.dbert.in'")

            # Intern 1: With regular domain
            conn.execute("""
                INSERT INTO enrollments (id, name, email, phone, college, domain, joining_date, payment_status, amount, timestamp)
                VALUES (9101, 'Aditi Rao', 'aditi.slots@test.dbert.in', '9876543210', 'IIT Madras', 'Full Stack Web Development', date('now'), 'Verified', 499, datetime('now'))
            """)
            conn.execute("""
                INSERT INTO intern_accounts (id, name, email, domain, is_active)
                VALUES (9101, 'Aditi Rao', 'aditi.slots@test.dbert.in', 'Full Stack Web Development', 1)
            """)

            # Intern 2: Without domain (NULL domain)
            conn.execute("""
                INSERT INTO enrollments (id, name, email, phone, college, domain, joining_date, payment_status, amount, timestamp)
                VALUES (9102, 'Varun Nair', 'varun.nodomain@test.dbert.in', '9876543211', 'NIT Trichy', NULL, date('now'), 'Verified', 499, datetime('now'))
            """)
            conn.execute("""
                INSERT INTO intern_accounts (id, name, email, domain, is_active)
                VALUES (9102, 'Varun Nair', 'varun.nodomain@test.dbert.in', NULL, 1)
            """)
            # Create a test mentor availability slot
            future_start = (datetime.now() + timedelta(days=2)).strftime('%Y-%m-%d 15:00:00')
            future_end = (datetime.now() + timedelta(days=2)).strftime('%Y-%m-%d 15:45:00')
            conn.execute("DELETE FROM mentor_availability_slots WHERE id = 9999")
            conn.execute("""
                INSERT INTO mentor_availability_slots (id, mentor_staff_id, start_time, end_time, topic, domain, capacity, seats_booked, is_booked)
                VALUES (9999, 1, ?, ?, 'Test Architecture Session', 'Full Stack Web Development', 30, 0, 0)
            """, (future_start, future_end))
            conn.commit()

    def tearDown(self):
        with get_db() as conn:
            conn.execute("DELETE FROM mentor_session_bookings WHERE intern_id IN (9101, 9102)")
            conn.execute("DELETE FROM mentor_availability_slots WHERE id = 9999")
            conn.execute("DELETE FROM attendance WHERE intern_id IN (9101, 9102)")
            conn.execute("DELETE FROM notifications WHERE intern_id IN (9101, 9102)")
            conn.execute("DELETE FROM intern_offer_letters WHERE intern_id IN (9101, 9102)")
            conn.execute("DELETE FROM course_enrollments WHERE intern_id IN (9101, 9102)")
            conn.execute("DELETE FROM enrollments WHERE id IN (9101, 9102)")
            conn.execute("DELETE FROM intern_accounts WHERE id IN (9101, 9102)")
            conn.execute("DELETE FROM user_sessions WHERE email LIKE '%@test.dbert.in'")
            conn.commit()

    def test_unauthenticated_redirect(self):
        res = self.client.get("/mentors/slots")
        self.assertEqual(res.status_code, 302)
        self.assertEqual(res.headers["Location"], "/intern/login")
        login = self.client.get(res.headers["Location"])
        self.assertEqual(login.status_code, 302)
        self.assertEqual(login.headers["Location"], "/#signin")

    def test_mentor_slots_page_loads_with_domain(self):
        token = create_session("aditi.slots@test.dbert.in", "intern")
        self.client.set_cookie("dbert_session", token)

        res = self.client.get("/mentors/slots")
        self.assertEqual(res.status_code, 200)
        html = res.data.decode("utf-8")
        self.assertIn("Choose a track and mentor", html)
        self.assertIn('id="mentorSelect"', html)
        self.assertIn('data-endpoint="/mentors/slots/9999/book"', html)
        self.assertIn('data-domain="Full Stack Web Development" aria-pressed="true"', html)
        self.assertIn("js/mentor-booking.js", html)
        self.assertIn("Full Stack Web Development", html)

    def test_mentor_slots_page_loads_with_null_domain(self):
        """Tests that intern with None/NULL domain renders without Undefined JSON serialization error."""
        token = create_session("varun.nodomain@test.dbert.in", "intern")
        self.client.set_cookie("dbert_session", token)

        res = self.client.get("/mentors/slots")
        self.assertEqual(res.status_code, 200)
        html = res.data.decode("utf-8")
        self.assertIn("Choose a track and mentor", html)
        self.assertIn('data-domain="All Tracks" aria-pressed="true"', html)
        self.assertIn("All Tracks", html)

    def test_book_slot_and_cancel_slot(self):
        token = create_session("aditi.slots@test.dbert.in", "intern")
        self.client.set_cookie("dbert_session", token)

        # 1. Book slot 9999
        res_book = self.client.post("/mentors/slots/9999/book")
        self.assertEqual(res_book.status_code, 200)
        data = res_book.get_json()
        self.assertEqual(data["status"], "success")

        # 2. Verify slot capacity incremented in DB
        with get_db() as conn:
            slot = conn.execute("SELECT seats_booked FROM mentor_availability_slots WHERE id = 9999").fetchone()
            self.assertEqual(slot["seats_booked"], 1)

            # Check that an in-app confirmation notification was created for intern 9101
            notif = conn.execute("SELECT * FROM notifications WHERE intern_id = 9101 AND kind = 'mentorship'").fetchone()
            self.assertIsNotNone(notif)
            self.assertIn("Confirmed", notif["title"])

        # 3. Pacing check: Cannot book another slot while one is active
        res_book_again = self.client.post("/mentors/slots/9999/book")
        self.assertEqual(res_book_again.status_code, 400)
        data_again = res_book_again.get_json()
        self.assertEqual(data_again["status"], "error")
        with get_db() as conn:
            self.assertEqual(conn.execute(
                "SELECT seats_booked FROM mentor_availability_slots WHERE id = 9999"
            ).fetchone()[0], 1)
            self.assertEqual(conn.execute(
                "SELECT COUNT(*) FROM notifications WHERE intern_id = 9101 AND kind = 'mentorship'"
            ).fetchone()[0], 1)

        # 4. Cancel reservation
        res_cancel = self.client.post("/mentors/slots/9999/cancel")
        self.assertEqual(res_cancel.status_code, 200)
        data_cancel = res_cancel.get_json()
        self.assertEqual(data_cancel["status"], "success")

        # 5. Verify seat restored
        with get_db() as conn:
            slot_after = conn.execute("SELECT seats_booked FROM mentor_availability_slots WHERE id = 9999").fetchone()
            self.assertEqual(slot_after["seats_booked"], 0)

            # Check cancellation notification
            canc_notif = conn.execute("SELECT * FROM notifications WHERE intern_id = 9101 AND title LIKE '%Cancelled%'").fetchone()
            self.assertIsNotNone(canc_notif)

    def test_mentor_console_attendee_roster_and_meeting_link(self):
        # 1. Intern books slot 9999 (owned by staff 1)
        token_intern = create_session("aditi.slots@test.dbert.in", "intern")
        self.client.set_cookie("dbert_session", token_intern)
        res_book = self.client.post("/mentors/slots/9999/book")
        self.assertEqual(res_book.status_code, 200)

        # 2. Authenticate the actual owner of the test slot.
        with get_db() as conn:
            owner = conn.execute("SELECT email FROM staff_accounts WHERE id = 1").fetchone()
        token_staff = create_session(owner["email"], "staff")
        self.client.set_cookie("dbert_session", token_staff)

        # 3. Request /staff/mentor-slots
        res_slots = self.client.get("/staff/mentor-slots")
        self.assertEqual(res_slots.status_code, 200)
        html = res_slots.data.decode("utf-8")

        # 4. Verify attendee roster rendered
        self.assertIn("<summary>1 attendee</summary>", html)
        self.assertIn("1 / 30 Interns", html)
        self.assertIn("Aditi Rao", html)
        self.assertIn("aditi.slots@test.dbert.in", html)
        self.assertIn("Meeting link pending", html)
        self.assertNotIn("https://meet.google.com/dbert-mentor-slot-9999", html)
        self.assertNotIn('href="None"', html)
        meeting = "https://meet.example.test/session-9999"
        update = self.client.post("/staff/mentor-slots/9999/details", data={"meeting_link": meeting})
        self.assertEqual(update.status_code, 303)
        roster = self.client.get("/staff/mentor-slots").get_data(as_text=True)
        self.assertIn(f'href="{meeting}"', roster)
        self.client.set_cookie("dbert_session", token_intern)
        learner = self.client.get("/mentors/slots").get_data(as_text=True)
        self.assertIn(f'href="{meeting}"', learner)

    def test_dev_impersonate_mentor_faculty(self):
        url = "/dev/impersonate?email=ananya.sen@dbert.in&target=/staff/mentor-slots"
        with patch.dict(os.environ, ENABLE_LOCAL_DEV_QA="0"):
            self.assertEqual(self.client.get(url).status_code, 404)
        with patch.dict(os.environ, ENABLE_LOCAL_DEV_QA="1"):
            self.assertEqual(self.client.get(url, headers={"X-Forwarded-For": "192.0.2.1"}).status_code, 404)
            res = self.client.get(url)
        self.assertEqual(res.status_code, 302)
        self.assertTrue(res.headers["Location"].endswith("/staff/mentor-slots"))

        # Follow into mentor console
        res_page = self.client.get("/staff/mentor-slots")
        self.assertEqual(res_page.status_code, 200)
        html = res_page.data.decode("utf-8")
        self.assertIn("Dr. Ananya Sen", html)
        self.assertIn("Mentor Faculty Console", html)


if __name__ == "__main__":
    unittest.main()
