
import json
from datetime import datetime, timezone
from pathlib import Path

from corpus_manifest import (
    MANIFEST_FILE,
    build_manifest,
    compare_manifests,
)

BASE_DIR = Path(__file__).resolve().parent.parent

REPORT_FILE = (
    BASE_DIR / "data" / "evaluation"
    / "corpus_sync_plan.json"
)


def build_sync_plan(previous, current):
    changes = compare_manifests(previous, current)

    old_elements = previous.get("elements", {})
    new_elements = current["elements"]

    operations = []

    for key in changes["added"]:
        element = new_elements[key]
        operations.append({
            "action": "ADD",
            "key": key,
            "type": element["type"],
            "source": element["source"],
            "requires_embedding": True,
        })

    for key in changes["modified"]:
        element = new_elements[key]
        operations.append({
            "action": "UPDATE",
            "key": key,
            "type": element["type"],
            "source": element["source"],
            "requires_embedding": True,
        })

    for key in changes["removed"]:
        element = old_elements[key]
        operations.append({
            "action": "DELETE",
            "key": key,
            "type": element["type"],
            "source": element["source"],
            "requires_embedding": False,
            "requires_human_confirmation": True,
        })

    # Si le PDF a change sans modification des
    # elements extraits, l'extraction peut etre
    # perimee : ne pas autoriser de synchronisation.
    changed_pdfs = changes["changed_pdfs"]

    changed_element_sources = {
        item["source"]
        for item in operations
    }

    stale_sources = sorted(
        source
        for source in changed_pdfs
        if source not in changed_element_sources
    )

    if stale_sources:
        status = "BLOCKED_REEXTRACTION_REQUIRED"
    elif operations or changed_pdfs:
        status = "CHANGES_DETECTED"
    else:
        status = "NO_CHANGES"

    return {
        "status": status,
        "dry_run": True,
        "operations": operations,
        "changed_pdfs": changed_pdfs,
        "stale_sources": stale_sources,
        "summary": {
            "add": sum(
                op["action"] == "ADD"
                for op in operations
            ),
            "update": sum(
                op["action"] == "UPDATE"
                for op in operations
            ),
            "delete": sum(
                op["action"] == "DELETE"
                for op in operations
            ),
        },
    }


def main():
    if not MANIFEST_FILE.is_file():
        raise FileNotFoundError(
            "Manifeste de reference absent."
        )

    previous = json.loads(
        MANIFEST_FILE.read_text(encoding="utf-8")
    )

    current = build_manifest()

    plan = build_sync_plan(previous, current)

    plan["timestamp_utc"] = datetime.now(
        timezone.utc
    ).isoformat()

    REPORT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    REPORT_FILE.write_text(
        json.dumps(
            plan,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print("=" * 55)
    print("MAINTIDOC SAN - PLAN SYNCHRONISATION")
    print("=" * 55)

    print("Statut :", plan["status"])
    print("Ajouts :", plan["summary"]["add"])
    print("Modifications :", plan["summary"]["update"])
    print("Suppressions :", plan["summary"]["delete"])
    print("PDF modifies :", plan["changed_pdfs"])

    if plan["stale_sources"]:
        print(
            "Extraction potentiellement obsolete :",
            plan["stale_sources"],
        )

    print("Mode :", "DRY-RUN")
    print("Qdrant : aucune modification")
    print("Rapport :", REPORT_FILE)


if __name__ == "__main__":
    main()
