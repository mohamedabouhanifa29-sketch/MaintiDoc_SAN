"""Tickets SAN-LAB 2000 : stockage pedagogique local, aucune action SAN reelle."""
import sqlite3
from contextlib import contextmanager
import uuid
from datetime import datetime, timezone
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "data" / "tickets" / "tickets.sqlite3"
EQUIPMENT = {"SAN-LAB-CTRL-01", "SAN-LAB-FC-01", "SAN-LAB 2000"}
LEVELS = {"low", "medium", "high", "critical"}


def now():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def connection():
    DB.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(DB), timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA busy_timeout=10000")
    db.execute("""CREATE TABLE IF NOT EXISTS tickets (
        id TEXT PRIMARY KEY, idem_key TEXT UNIQUE NOT NULL,
        equipment TEXT NOT NULL, title TEXT NOT NULL, description TEXT NOT NULL,
        severity TEXT NOT NULL, status TEXT NOT NULL,
        requested_by TEXT NOT NULL, approved_by TEXT, created_at TEXT NOT NULL,
        approved_at TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS audit_events (
        id TEXT PRIMARY KEY, ticket_id TEXT NOT NULL, event TEXT NOT NULL,
        actor TEXT NOT NULL, at TEXT NOT NULL)""")
    db.commit()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def log(db, ticket_id, event, actor):
    db.execute("INSERT INTO audit_events VALUES (?, ?, ?, ?, ?)",
               (uuid.uuid4().hex, ticket_id, event, actor, now()))


def record(row):
    return dict(row) if row else None


def create_ticket(equipment, title, description, severity, requested_by, idempotency_key):
    """Cree UNIQUEMENT un brouillon. Approbation humaine separee obligatoire."""
    if equipment not in EQUIPMENT:
        raise ValueError("Equipement fictif inconnu")
    if severity not in LEVELS:
        raise ValueError("Gravite non autorisee")
    if any(not isinstance(x, str) or not x.strip() or len(x) > 2000
           for x in (title, description, requested_by, idempotency_key)):
        raise ValueError("Champ vide ou trop long")
    with connection() as db:
        existing = db.execute("SELECT * FROM tickets WHERE idem_key=?", (idempotency_key,)).fetchone()
        if existing:
            if (existing["equipment"], existing["title"], existing["description"],
                existing["severity"], existing["requested_by"]) != (
                equipment, title.strip(), description.strip(), severity, requested_by):
                raise ValueError("Cle idempotence reutilisee avec un autre contenu")
            return record(existing)
        ticket_id = "SAN-" + uuid.uuid4().hex[:10].upper()
        db.execute("""INSERT INTO tickets
            (id, idem_key, equipment, title, description, severity, status,
             requested_by, approved_by, created_at, approved_at)
            VALUES (?, ?, ?, ?, ?, ?, 'draft', ?, NULL, ?, NULL)""",
            (ticket_id, idempotency_key, equipment, title.strip(),
             description.strip(), severity, requested_by, now()))
        log(db, ticket_id, "DRAFT_CREATED", requested_by)
        return record(db.execute("SELECT * FROM tickets WHERE id=?", (ticket_id,)).fetchone())


def get_open_tickets(equipment=None):
    if equipment is not None and equipment not in EQUIPMENT:
        raise ValueError("Equipement fictif inconnu")
    with connection() as db:
        if equipment:
            rows = db.execute(
                "SELECT * FROM tickets WHERE equipment=? ORDER BY created_at DESC LIMIT 100",
                (equipment,)).fetchall()
        else:
            rows = db.execute(
                "SELECT * FROM tickets ORDER BY created_at DESC LIMIT 100").fetchall()
    return [record(r) for r in rows]


def get_equipment_history(equipment):
    return {"equipment": equipment, "simulated": True,
            "tickets": get_open_tickets(equipment)}


def approve_ticket(ticket_id, approver, role):
    """Administration seulement; jamais un outil MCP accessible au LLM."""
    if role != "supervisor":
        raise PermissionError("Seul un superviseur peut approuver")
    if not approver or not approver.strip():
        raise ValueError("Identite de superviseur requise")
    with connection() as db:
        row = db.execute("SELECT * FROM tickets WHERE id=?", (ticket_id,)).fetchone()
        if not row:
            raise ValueError("Ticket introuvable")
        if row["status"] != "draft":
            raise ValueError("Ticket deja traite")
        if row["requested_by"] == approver:
            raise PermissionError("Auto-approbation interdite")
        db.execute("UPDATE tickets SET status='approved',approved_by=?,approved_at=? WHERE id=?",
                   (approver, now(), ticket_id))
        log(db, ticket_id, "HUMAN_APPROVED", approver)
        return record(db.execute("SELECT * FROM tickets WHERE id=?", (ticket_id,)).fetchone())


def audit_events():
    with connection() as db:
        return [record(x) for x in db.execute(
            "SELECT * FROM audit_events ORDER BY at DESC LIMIT 100").fetchall()]
