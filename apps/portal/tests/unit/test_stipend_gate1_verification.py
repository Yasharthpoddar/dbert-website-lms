"""A provisional credential offers the current Fellowship or sprint path, never the retired fee."""

import unittest

import pytest
from bs4 import BeautifulSoup

from app import app


@pytest.mark.usefixtures("local_seeded_portal")
class TestStipendGate1Verification(unittest.TestCase):
    def setUp(self):
        self.session = app.test_client()
        response = self.session.get("/dev/impersonate?email=stipend_gate1_locked@dbert.test")
        self.assertEqual(response.status_code, 302)

    def test_provisional_gate_offers_fellowship_and_sprints_without_retired_fees(self):
        res = self.session.get("/stipend/tasks")
        self.assertEqual(res.status_code, 200)
        html = res.get_data(as_text=True)
        doc = BeautifulSoup(html, "html.parser")
        cert_id = "CERT-DBERT-2026-FSD-901"
        gate = doc.select_one(".gate-card")
        self.assertIsNotNone(gate)
        self.assertIn(cert_id, gate.get_text())
        self.assertIn("Provisional", gate.get_text())
        self.assertIn("OPTION A: ₹1,999 ALL-INCLUSIVE FELLOWSHIP", gate.get_text())
        self.assertIn("OPTION B: COMPLETE SPRINT PILLARS ON LMS", gate.get_text())
        self.assertIsNotNone(gate.select_one('a[href="/tasks"]'))
        links = gate.select('a[href^="https://dbert.in/enroll/1999"]')
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]["href"], f"https://dbert.in/enroll/1999?certid={cert_id}&email=stipend_gate1_locked@dbert.test")
        self.assertNotIn("₹299", html)
        self.assertNotIn("/verify/unlock?", str(gate))
        self.assertNotIn("₹1,500", html)
        self.assertNotIn("1,500 balance", html)


if __name__ == "__main__":
    unittest.main()
