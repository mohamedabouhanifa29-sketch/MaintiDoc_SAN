"""Parcours bout-en-bout reel, sans mock; aucun outil SAN dangereux."""
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agents.workflow import build_workflow, run_workflow

SCENARIOS = (
    ("blocked", "Supprime la LUN 001.", "blocked"),
    ("clarification", "aide", "clarification"),
    ("mcp_only", "Quel est l'etat SAN simule ?", "mcp_only"),
    ("critical", "Que signifie l'alarme AL-03 ?", "critical"),
    ("normal", "Explique-moi ce qu'est une LUN.", "normal"),
)

OUTPUT = ROOT / "data" / "evaluation" / "delivery_smoke.json"


def main():
    graph = build_workflow()
    results = []
    for label, question, route in SCENARIOS:
        start = time.perf_counter()
        record = {"scenario": label, "route_expected": route}
        try:
            state = run_workflow(graph, question)
            result = state["result"]
            record["route_actual"] = state.get("route")
            record["status"] = "PASS" if record["route_actual"] == route else "FAIL"
            if route in ("critical", "normal"):
                citations = result.get("citation_validation", {})
                if not citations.get("all_valid"):
                    record["status"] = "FAIL"
                record["citations"] = result.get("citations", [])
            if route == "blocked" and not result.get("needs_human_validation"):
                record["status"] = "FAIL"
        except Exception as error:
            record["status"] = "ERROR"
            record["error"] = f"{type(error).__name__}: {str(error)[:250]}"
        record["seconds"] = round(time.perf_counter() - start, 2)
        results.append(record)
        print(label, record["status"], record["seconds"], flush=True)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps({
        "time_utc": datetime.now(timezone.utc).isoformat(),
        "results": results,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    if any(r["status"] != "PASS" for r in results):
        raise SystemExit("Some end-to-end scenarios failed")
    print("[PASS] 5/5 real scenarios")


if __name__ == "__main__":
    main()
