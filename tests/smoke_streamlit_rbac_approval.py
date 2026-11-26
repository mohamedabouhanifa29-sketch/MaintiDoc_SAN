"""Teste l'UI superviseur/technicien sur un registre SQLite TEMPORAIRE."""
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agents import ticket_store as tickets


def run():
    with tempfile.TemporaryDirectory() as folder:
        with patch.object(tickets, "DB", Path(folder) / "test_tickets.sqlite3"):
            ticket = tickets.create_ticket(
                "SAN-LAB-FC-01", "Test UI AL-03",
                "Validation en deux personnes", "high", "demo_tech", "smoke-ui-01"
            )
            at = AppTest.from_file(str(ROOT / "app" / "streamlit_app.py"),
                                  default_timeout=90)
            at.session_state["auth_user"] = {"username": "demo_tech", "role": "technician"}
            at.run()
            assert not list(at.exception), [e.message for e in at.exception]
            at.radio[0].set_value("Tickets SAN")
            at.run()
            assert not list(at.exception), [e.message for e in at.exception]
            assert not [b for b in at.button if b.label == "Approuver humainement"], (
                "Technicien ne devrait jamais avoir le bouton d'approbation"
            )
            print("[PASS] Technicien sans privilege d'approbation")

            at.session_state["auth_user"] = {
                "username": "demo_supervisor", "role": "supervisor"
            }
            at.run()
            assert not list(at.exception), [e.message for e in at.exception]
            at.radio[0].set_value("Tickets SAN")
            at.run()
            assert not list(at.exception), [e.message for e in at.exception]
            buttons = [b for b in at.button if b.label == "Approuver humainement"]
            assert buttons, "Bouton d'approbation absent pour superviseur"
            buttons[0].click().run()
            assert not list(at.exception), [e.message for e in at.exception]
            current = tickets.get_open_tickets()[0]
            assert current["id"] == ticket["id"]
            assert current["status"] == "approved"
            assert current["approved_by"] == "demo_supervisor"
            print("[PASS] Superviseur approuve un ticket dans Streamlit")
            assert [x["event"] for x in tickets.audit_events()] == [
                "HUMAN_APPROVED", "DRAFT_CREATED"
            ], tickets.audit_events()
            print("[PASS] Audit du flux d'approbation")


if __name__ == "__main__":
    run()
