"""Local authentication with PBKDF2 and role-based permissions (pedagogical deployment)."""
import getpass
from contextlib import contextmanager
import hashlib
import hmac
import secrets
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "data" / "private" / "users.sqlite3"
ROLES = {"viewer", "technician", "supervisor"}
ITERATIONS = 450_000


@contextmanager
def connect():
    DB.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(DB), timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS users (
        username TEXT PRIMARY KEY, salt TEXT NOT NULL, password_hash TEXT NOT NULL,
        role TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL)""")
    db.commit()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def hash_password(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                              bytes.fromhex(salt), ITERATIONS).hex()


def user_count():
    with connect() as db:
        return db.execute("SELECT count(*) FROM users").fetchone()[0]


def add_user(username, password, role="viewer"):
    username = username.strip().lower()
    if not (3 <= len(username) <= 64 and username.replace("_", "").isalnum()):
        raise ValueError("Identifiant invalide")
    if role not in ROLES:
        raise ValueError("Role invalide")
    if len(password) < 12:
        raise ValueError("Mot de passe: 12 caracteres minimum")
    salt = secrets.token_hex(16)
    with connect() as db:
        if not user_count() and role != "supervisor":
            raise PermissionError("Le premier utilisateur doit etre superviseur")
        db.execute("INSERT INTO users VALUES (?, ?, ?, ?, 1, ?)",
                   (username, salt, hash_password(password, salt), role,
                    datetime.now(timezone.utc).isoformat()))


def authenticate(username, password):
    if not isinstance(username, str) or not isinstance(password, str):
        return None
    with connect() as db:
        row = db.execute("SELECT * FROM users WHERE username=? AND active=1",
                         (username.strip().lower(),)).fetchone()
    if not row:
        # Avoid leaking whether the username exists by still doing a KDF.
        hash_password(password, "00" * 16)
        return None
    if not hmac.compare_digest(hash_password(password, row["salt"]), row["password_hash"]):
        return None
    return {"username": row["username"], "role": row["role"]}


def allowed(role, action):
    permissions = {
        "viewer": {"read"},
        "technician": {"read", "create_draft"},
        "supervisor": {"read", "create_draft", "approve", "audit"},
    }
    return action in permissions.get(role, set())


def cli():
    if len(sys.argv) < 2 or sys.argv[1] not in {"init-admin", "add-user"}:
        print("Usage: python agents/auth_local.py init-admin | add-user")
        return 2
    if sys.argv[1] == "init-admin" and user_count():
        raise RuntimeError("Administrateur deja configure")
    if sys.argv[1] == "add-user":
        if not user_count():
            raise RuntimeError("Creer d'abord un administrateur")
        supervisor = input("Identifiant du superviseur : ").strip()
        supervisor_password = getpass.getpass("Mot de passe du superviseur : ")
        verified = authenticate(supervisor, supervisor_password)
        if not verified or verified["role"] != "supervisor":
            raise PermissionError("Authentification superviseur requise")
    name = input("Identifiant : ").strip()
    role = "supervisor" if sys.argv[1] == "init-admin" else input(
        "Role (viewer/technician/supervisor) : ").strip()
    password = getpass.getpass("Mot de passe (12+ caracteres) : ")
    confirm = getpass.getpass("Confirmer : ")
    if password != confirm:
        raise ValueError("Les mots de passe ne correspondent pas")
    add_user(name, password, role)
    print("Compte cree :", name, role)
    return 0


if __name__ == "__main__":
    raise SystemExit(cli())
