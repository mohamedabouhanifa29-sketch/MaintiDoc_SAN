"""Smoke test Streamlit : la page de connexion s'affiche sans erreur."""
from pathlib import Path
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent
at = AppTest.from_file(str(ROOT / "app" / "streamlit_app.py"), default_timeout=60)
at.run()
errors = [str(x.message) for x in at.exception]
assert not errors, errors
titles = [x.value for x in at.title]
assert any("Connexion" in str(x) for x in titles), titles
print("[PASS] Streamlit login page renders; app protected")
