import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agents import auth_local as auth
from agents import ticket_store as tickets


class TestTickets(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        db = Path(self.tmp.name)
        self.p1 = patch.object(tickets, "DB", db / "tickets.sqlite3")
        self.p2 = patch.object(auth, "DB", db / "users.sqlite3")
        self.p1.start()
        self.p2.start()
        self.addCleanup(self.p1.stop)
        self.addCleanup(self.p2.stop)

    def draft(self, key="idem-1"):
        return tickets.create_ticket("SAN-LAB-FC-01", "Alarme AL-03",
                                     "A examiner par un technicien", "critical",
                                     "tech01", key)

    def test_draft_is_not_approved(self):
        self.assertEqual(self.draft()["status"], "draft")

    def test_idempotent(self):
        self.assertEqual(self.draft()["id"], self.draft()["id"])

    def test_idempotency_collision_rejected(self):
        self.draft()
        with self.assertRaises(ValueError):
            tickets.create_ticket("SAN-LAB-FC-01", "Different",
                                  "A examiner par un technicien", "critical",
                                  "tech01", "idem-1")

    def test_invalid_equipment_rejected(self):
        with self.assertRaises(ValueError):
            tickets.create_ticket("REAL-SAN", "Alarm", "d", "high", "tech01", "k")

    def test_approval_restricted(self):
        t = self.draft()
        with self.assertRaises(PermissionError):
            tickets.approve_ticket(t["id"], "viewer", "viewer")
        with self.assertRaises(PermissionError):
            tickets.approve_ticket(t["id"], "tech01", "supervisor")
        self.assertEqual(tickets.approve_ticket(
            t["id"], "chief", "supervisor")["status"], "approved")
        with self.assertRaises(ValueError):
            tickets.approve_ticket(t["id"], "chief", "supervisor")

    def test_history_and_audit(self):
        self.draft()
        self.assertEqual(len(tickets.get_equipment_history("SAN-LAB-FC-01")["tickets"]), 1)
        self.assertEqual(tickets.audit_events()[0]["event"], "DRAFT_CREATED")

    def test_password_and_rbac(self):
        auth.add_user("chief", "LongSecurePassword123", "supervisor")
        self.assertIsNone(auth.authenticate("chief", "bad"))
        self.assertEqual(auth.authenticate("chief", "LongSecurePassword123")["role"], "supervisor")
        self.assertFalse(auth.allowed("viewer", "approve"))
        self.assertTrue(auth.allowed("supervisor", "approve"))


if __name__ == "__main__":
    unittest.main()
