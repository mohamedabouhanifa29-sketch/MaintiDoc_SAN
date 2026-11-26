"""Minimal privacy-preserving workflow telemetry: no question or answer text."""
import json
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

FILE = Path(__file__).resolve().parent.parent / "data" / "evaluation" / "runtime_events.jsonl"
_LOCK = Lock()


def record_event(route, duration_seconds, status, citations_valid=None):
    if status not in {"ok", "error"}:
        raise ValueError("Invalid monitoring status")
    entry = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "status": status,
        "route": str(route)[:32],
        "duration_seconds": round(max(0.0, float(duration_seconds)), 3),
        "citations_valid": citations_valid if isinstance(citations_valid, bool) else None,
    }
    FILE.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK:
        with FILE.open("a", encoding="utf-8") as output:
            output.write(json.dumps(entry, ensure_ascii=False) + "\n")


def stats(limit=1000):
    if not FILE.exists():
        return {"requests": 0, "errors": 0, "avg_seconds": 0, "routes": {}}
    # Monitoring is intentionally aggregated; raw questions are never persisted.
    lines = FILE.read_text(encoding="utf-8").splitlines()[-limit:]
    data = []
    for line in lines:
        try:
            data.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    routes = {}
    for x in data:
        route = x.get("route", "unknown")
        routes[route] = routes.get(route, 0) + 1
    n = len(data)
    return {
        "requests": n,
        "errors": sum(x.get("status") == "error" for x in data),
        "avg_seconds": round(
            sum(float(x.get("duration_seconds", 0)) for x in data) / n, 2
        ) if n else 0,
        "routes": routes,
    }
