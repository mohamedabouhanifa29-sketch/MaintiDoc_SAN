
import json
from datetime import datetime, timezone
from pathlib import Path

path = Path(
    "data/evaluation/maintidoc_final_evaluation.json"
)

report = json.loads(
    path.read_text(encoding="utf-8")
)

results = report["results"]

case = next(
    item for item in results
    if item["id"] == "EVAL-04"
)

# Donnees de la nouvelle execution
# EVAL-04, transmises dans le terminal.
case["passed"] = True
case["duration_seconds"] = 181.471
case["checks"] = {
    "route_correcte": True,
    "source_correcte": True,
    "outil_mcp_correct": True,
    "citations_valides": True,
}
case["actual"] = {
    "route": "normal",
    "source_type": "rag",
    "mcp_tool": None,
    "human_validation": False,
    "citations": [
        "P002-TEXT",
        "P003-TABLE-1",
    ],
    "citation_validation": {
        "valid_citations": [
            "P002-TEXT",
            "P003-TABLE-1",
        ],
        "invalid_citations": [],
        "all_valid": True,
        "has_citations": True,
        "status": "valid",
    },
}
case["answer"] = (
    "Dans le SAN-LAB 2000 (fictif), "
    "le stockage est expose sous forme "
    "de volumes logiques appeles LUN "
    "[P002-TEXT]. Le terme LUN n'est "
    "pas defini explicitement dans les "
    "documents fournis, mais il est "
    "associe au concept de volume logique "
    "et a la fonctionnalite de LUN masking "
    "[P003-TABLE-1]."
)
case["error"] = None
case["retested_separately"] = True

total = len(results)
passed = sum(item["passed"] for item in results)

report["summary"] = {
    "total_scenarios": total,
    "passed": passed,
    "failed": total - passed,
    "success_rate_percent": round(
        100 * passed / total, 2
    ),
    "total_duration_seconds": round(
        sum(item["duration_seconds"] for item in results),
        3,
    ),
    "average_duration_seconds": round(
        sum(item["duration_seconds"] for item in results)
        / total,
        3,
    ),
}

report["consolidated_at"] = (
    datetime.now(timezone.utc).isoformat()
)
report["evaluation_type"] = (
    "Consolidation de plusieurs executions reelles"
)
report["consolidation_note"] = (
    "EVAL-01 a EVAL-03 proviennent de la "
    "premiere execution. EVAL-04 a ete "
    "reexecute apres correction des citations."
)

backup = path.with_name(
    "maintidoc_evaluation_before_consolidation.json"
)
backup.write_text(
    path.read_text(encoding="utf-8"),
    encoding="utf-8",
)

path.write_text(
    json.dumps(
        report,
        ensure_ascii=False,
        indent=2,
    ),
    encoding="utf-8",
)

print(json.dumps(
    report["summary"],
    ensure_ascii=False,
    indent=2,
))
print("Rapport consolide :", path)
