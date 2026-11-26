"""Smoke Streamlit dans une session de test privee, sans divulguer de mot de passe."""
from pathlib import Path
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent
at = AppTest.from_file(str(ROOT / "app" / "streamlit_app.py"), default_timeout=60)
at.session_state["auth_user"] = {"username": "test-supervisor", "role": "supervisor"}
at.run()
assert not list(at.exception), [e.message for e in at.exception]

for page in ("Tickets SAN", "Revue OCR", "Administration", "Evaluation", "Documents"):
    at.radio[0].set_value(page)
    at.run()
    assert not list(at.exception), (page, [e.message for e in at.exception])
    print("[PASS] Streamlit page", page)
