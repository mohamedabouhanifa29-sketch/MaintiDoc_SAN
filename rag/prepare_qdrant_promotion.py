
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from qdrant_connection import connect_qdrant
from qdrant_version_pin import get_version
from verify_pdf_extraction import PDF_FILE, sha256_file


ROOT = Path(__file__).resolve().parent.parent
EVAL_DIR = ROOT / "data/evaluation"

STAGING_FILE = EVAL_DIR / "staging_indexes.json"
VALIDATION_FILE = EVAL_DIR / "staging_validation.json"
METRICS_FILE = EVAL_DIR / "staging_metrics_comparison.json"
PLAN_FILE = EVAL_DIR / "qdrant_promotion_plan.json"

ALIASES = {
    "text": "maintidoc_active_text",
    "images": "maintidoc_active_images",
}

PRODUCTION = {
    "text": "maintidoc_text",
    "images": "maintidoc_images",
}

DIMENSIONS = {
    "text": 1024,
    "images": 512,
}

METRICS = (
    "Recall@5",
    "MRR@10",
    "nDCG@5",
)


def read_json(path):
    if not path.is_file():
        raise RuntimeError(f"Rapport absent : {path}")

    return json.loads(
        path.read_text(encoding="utf-8")
    )


def alias_map(client):
    return {
        item.alias_name: item.collection_name
        for item in client.get_aliases().aliases
    }


def validate_metrics(report, staging_name):
    if report.get("staging_collection") != staging_name:
        raise RuntimeError(
            "Le rapport de metriques concerne "
            "une autre collection."
        )

    if report.get("production_collection") != PRODUCTION["text"]:
        raise RuntimeError(
            "Collection de reference incorrecte."
        )

    if report.get("questions_count", 0) < 4:
        raise RuntimeError(
            "Nombre de questions insuffisant."
        )

    production = report["production_after"]
    staging = report["staging_after"]

    deltas = {}

    for metric in METRICS:
        old = float(production[metric])
        new = float(staging[metric])

        if not (0 <= old <= 1 and 0 <= new <= 1):
            raise RuntimeError(
                f"Metrique invalide : {metric}"
            )

        delta = round(new - old, 6)

        if delta < -0.000001:
            raise RuntimeError(
                f"Regression detectee : "
                f"{metric} = {delta}"
            )

        deltas[metric] = delta

    return deltas


def main():
    staging_report = read_json(STAGING_FILE)
    validation = read_json(VALIDATION_FILE)
    metrics = read_json(METRICS_FILE)

    if staging_report.get("status") != "STAGING_READY":
        raise RuntimeError("Staging non pret.")

    if validation.get("status") != "PASS":
        raise RuntimeError("Validation staging absente.")

    pdf_hash = sha256_file(PDF_FILE)

    if pdf_hash != staging_report.get("pdf_sha256"):
        raise RuntimeError(
            "Le PDF a change depuis l'indexation."
        )

    candidate = staging_report["collections"]

    version = get_version(
        candidate["text"],
        candidate["images"],
    )

    if not version.startswith("staging_"):
        raise RuntimeError(
            "Version candidate non autorisee."
        )

    deltas = validate_metrics(
        metrics,
        candidate["text"],
    )

    client = connect_qdrant()
    current_aliases = alias_map(client)

    for category in ("text", "images"):
        active_alias = ALIASES[category]
        current = PRODUCTION[category]
        new = candidate[category]

        if current_aliases.get(active_alias) != current:
            raise RuntimeError(
                f"Alias actif inattendu : {active_alias}"
            )

        expected_name = f"maintidoc_stage_{category}_"

        if not new.startswith(expected_name):
            raise RuntimeError(
                f"Nom de collection interdit : {new}"
            )

        if new == current:
            raise RuntimeError(
                "La candidate est deja en production."
            )

        result = validation["collections"][category]

        if result.get("collection") != new:
            raise RuntimeError(
                f"Rapport de validation incompatible : {category}"
            )

        if result.get("status") != "PASS":
            raise RuntimeError(
                f"Index non valide : {category}"
            )

        if result.get("dimension") != DIMENSIONS[category]:
            raise RuntimeError(
                f"Dimension incorrecte : {category}"
            )

        expected_count = staging_report["points"][category]

        if result.get("points") != expected_count:
            raise RuntimeError(
                f"Nombre de points incoherent : {category}"
            )

        if not client.collection_exists(new):
            raise RuntimeError(
                f"Collection candidate absente : {new}"
            )

        if not client.collection_exists(current):
            raise RuntimeError(
                f"Collection actuelle absente : {current}"
            )

        actual_count = client.count(
            collection_name=new,
            exact=True,
        ).count

        if actual_count != expected_count:
            raise RuntimeError(
                f"Nombre de vecteurs incorrect : {new}"
            )

    plan = {
        "created_at_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "status": "DRY_RUN_READY",
        "execute": False,
        "current_version": "production_v1",
        "candidate_version": version,
        "pdf_sha256": pdf_hash,
        "aliases": ALIASES,
        "from_collections": PRODUCTION,
        "to_collections": candidate,
        "metrics_delta": deltas,
        "retain_old_collections": True,
        "rollback_target": PRODUCTION,
        "human_approval_required": True,
    }

    canonical = json.dumps(
        plan,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")

    plan["plan_sha256"] = hashlib.sha256(
        canonical
    ).hexdigest()

    PLAN_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    PLAN_FILE.write_text(
        json.dumps(
            plan,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print("=" * 55)
    print("MAINTIDOC - PLAN DE PROMOTION QDRANT")
    print("=" * 55)

    print("Version actuelle :", plan["current_version"])
    print("Version candidate :", version)

    print("\nCollections candidates :")
    print("Texte :", candidate["text"])
    print("Images :", candidate["images"])

    print("\nDifferences de metriques :")
    for metric, delta in deltas.items():
        print(f"{metric}: {delta:+.4f}")

    print("\nMODE : SIMULATION UNIQUEMENT")
    print("Aucun alias modifie.")
    print("Aucune collection supprimee.")
    print("Plan :", PLAN_FILE)


if __name__ == "__main__":
    main()
