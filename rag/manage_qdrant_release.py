
import argparse
import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from filelock import FileLock, Timeout
from qdrant_client import models

from qdrant_connection import connect_qdrant
from verify_pdf_extraction import PDF_FILE, sha256_file
from qdrant_version_pin import get_version


ROOT = Path(__file__).resolve().parent.parent
EVAL = ROOT / "data/evaluation"

PLAN_PATH = EVAL / "qdrant_promotion_plan.json"
STAGING_PATH = EVAL / "staging_indexes.json"
VALIDATION_PATH = EVAL / "staging_validation.json"
METRICS_PATH = EVAL / "staging_metrics_comparison.json"

JOURNAL_DIR = ROOT / "data/evaluation/release_journal"

ALIASES = {
    "text": "maintidoc_active_text",
    "images": "maintidoc_active_images",
}

DIMENSIONS = {"text": 1024, "images": 512}


def read_json(path):
    return json.loads(
        path.read_text(encoding="utf-8")
    )


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            data,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def now():
    return datetime.now(timezone.utc).isoformat()


def alias_map(client):
    return {
        a.alias_name: a.collection_name
        for a in client.get_aliases().aliases
    }


def check_aliases(client, expected):
    current = alias_map(client)

    for category, alias in ALIASES.items():
        actual = current.get(alias)

        if actual != expected[category]:
            raise RuntimeError(
                f"Alias {alias} inattendu : {actual}"
            )


def verify_plan_hash(plan):
    supplied = plan.get("plan_sha256")
    unsigned = {
        key: value
        for key, value in plan.items()
        if key != "plan_sha256"
    }

    raw = json.dumps(
        unsigned,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")

    actual = hashlib.sha256(raw).hexdigest()

    if not supplied or supplied != actual:
        raise RuntimeError(
            "Empreinte du plan invalide."
        )


def verify_collection(client, name, count, dimension):
    if not client.collection_exists(name):
        raise RuntimeError(
            f"Collection absente : {name}"
        )

    info = client.get_collection(name)
    vectors = info.config.params.vectors

    if isinstance(vectors, dict) or vectors.size != dimension:
        raise RuntimeError(
            f"Dimension incorrecte : {name}"
        )

    actual = client.count(
        collection_name=name,
        exact=True,
    ).count

    if actual != count:
        raise RuntimeError(
            f"Nombre de points incorrect : {name}"
        )


def preflight(client, plan):
    verify_plan_hash(plan)

    if (
        plan.get("status") != "DRY_RUN_READY"
        or plan.get("execute") is not False
        or plan.get("human_approval_required") is not True
        or plan.get("retain_old_collections") is not True
    ):
        raise RuntimeError("Plan non autorise.")

    if plan.get("aliases") != ALIASES:
        raise RuntimeError("Alias inattendus.")

    if sha256_file(PDF_FILE) != plan["pdf_sha256"]:
        raise RuntimeError("PDF modifie.")

    staging = read_json(STAGING_PATH)
    validation = read_json(VALIDATION_PATH)
    metrics = read_json(METRICS_PATH)

    source = plan["from_collections"]
    target = plan["to_collections"]

    if source != {
        "text": "maintidoc_text",
        "images": "maintidoc_images",
    }:
        raise RuntimeError("Source non autorisee.")

    if target != staging["collections"]:
        raise RuntimeError(
            "Le staging ne correspond plus au plan."
        )

    if staging.get("pdf_sha256") != plan["pdf_sha256"]:
        raise RuntimeError("Empreintes PDF differentes.")

    if validation.get("status") != "PASS":
        raise RuntimeError("Validation staging absente.")

    version = get_version(
        target["text"],
        target["images"],
    )

    if version != plan["candidate_version"]:
        raise RuntimeError("Version candidate incorrecte.")

    if not re.fullmatch(
        r"staging_[0-9a-f]{12}",
        version,
    ):
        raise RuntimeError("Version staging non autorisee.")

    if (
        metrics.get("staging_collection") != target["text"]
        or metrics.get("production_collection") != source["text"]
        or metrics.get("questions_count", 0) < 4
    ):
        raise RuntimeError("Rapport metriques incompatible.")

    for metric in ("Recall@5", "MRR@10", "nDCG@5"):
        before = float(metrics["production_after"][metric])
        after = float(metrics["staging_after"][metric])

        if not (0 <= before <= 1 and 0 <= after <= 1):
            raise RuntimeError(f"Metrique invalide : {metric}")

        if after + 0.000001 < before:
            raise RuntimeError(f"Regression : {metric}")

    for category in ("text", "images"):
        entry = validation["collections"][category]

        if (
            entry["collection"] != target[category]
            or entry["status"] != "PASS"
            or entry["dimension"] != DIMENSIONS[category]
            or entry["points"] != staging["points"][category]
        ):
            raise RuntimeError(
                f"Validation incoherente : {category}"
            )

        verify_collection(
            client,
            target[category],
            entry["points"],
            DIMENSIONS[category],
        )

    check_aliases(client, source)

    return source, target


def switch_aliases(client, source, target):
    # Une seule operation Qdrant pour les deux alias.
    operations = []

    for category in ("text", "images"):
        alias = ALIASES[category]

        operations.extend([
            models.DeleteAliasOperation(
                delete_alias=models.DeleteAlias(
                    alias_name=alias,
                )
            ),
            models.CreateAliasOperation(
                create_alias=models.CreateAlias(
                    alias_name=alias,
                    collection_name=target[category],
                )
            ),
        ])

    # Verifier juste avant la modification.
    check_aliases(client, source)

    client.update_collection_aliases(
        change_aliases_operations=operations
    )

    check_aliases(client, target)


def confirm(expected):
    answer = input(
        f"\nPour confirmer, tape exactement : {expected}\n> "
    ).strip()

    if answer != expected:
        raise RuntimeError(
            "Confirmation incorrecte : operation annulee."
        )


def promote(client):
    plan = read_json(PLAN_PATH)
    source, target = preflight(client, plan)

    print("Prevalidation : PASS")
    print("Version actuelle :", plan["current_version"])
    print("Version candidate :", plan["candidate_version"])
    print("Anciennes collections conservees.")

    confirm("PROMOUVOIR " + plan["candidate_version"])

    journal = {
        "id": uuid.uuid4().hex,
        "created_at_utc": now(),
        "status": "PREPARED",
        "plan_sha256": plan["plan_sha256"],
        "from_collections": source,
        "to_collections": target,
    }

    path = JOURNAL_DIR / f"{journal['id']}.json"
    save_json(path, journal)

    try:
        switch_aliases(client, source, target)
        journal["status"] = "COMMITTED"
    except Exception:
        journal["status"] = "VERIFY_MANUALLY"
        raise
    finally:
        journal["updated_at_utc"] = now()
        save_json(path, journal)

    print("Promotion terminee.")
    print("Journal :", path)


def rollback(client, journal_path):
    path = Path(journal_path).resolve()

    if path.parent != JOURNAL_DIR.resolve():
        raise RuntimeError("Journal hors du dossier autorise.")

    journal = read_json(path)

    if journal.get("status") != "COMMITTED":
        raise RuntimeError(
            "Journal non confirme comme promotion valide."
        )

    source = journal["to_collections"]
    target = journal["from_collections"]

    get_version(source["text"], source["images"])
    get_version(target["text"], target["images"])

    check_aliases(client, source)

    for category in ("text", "images"):
        if not client.collection_exists(target[category]):
            raise RuntimeError(
                "Ancienne collection absente."
            )

    print("Retour arriere vers :", target)
    confirm("ROLLBACK " + journal["id"])

    try:
        switch_aliases(client, source, target)
    except Exception:
        journal["status"] = "ROLLBACK_VERIFY_MANUALLY"
        raise
    else:
        journal["status"] = "ROLLED_BACK"
    finally:
        journal["updated_at_utc"] = now()
        save_json(path, journal)

    print("Rollback termine.")


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--apply",
        action="store_true",
        help="Demande une promotion avec confirmation",
    )

    parser.add_argument(
        "--rollback",
        metavar="JOURNAL_JSON",
        help="Demande un retour arriere avec confirmation",
    )

    args = parser.parse_args()

    if args.apply and args.rollback:
        parser.error(
            "Choisir promotion OU rollback."
        )

    client = connect_qdrant()

    if args.rollback or args.apply:
        JOURNAL_DIR.mkdir(parents=True, exist_ok=True)
        lock_file = JOURNAL_DIR / "promotion.lock"
        try:
            with FileLock(str(lock_file), timeout=0):
                if args.rollback:
                    rollback(client, args.rollback)
                else:
                    promote(client)
        except Timeout as error:
            raise RuntimeError(
                "Une autre operation de publication est deja en cours."
            ) from error
        return

    # Comportement par defaut : lecture seule.
    plan = read_json(PLAN_PATH)
    source, target = preflight(client, plan)

    print("=" * 55)
    print("MAINTIDOC - PREFLIGHT PROMOTION")
    print("=" * 55)
    print("Status : PASS")
    print("Mode : READ ONLY")
    print("Source :", source)
    print("Candidate :", target)
    print("Version :", plan["candidate_version"])
    print("Aucun alias modifie.")
    print("Aucune collection supprimee.")


if __name__ == "__main__":
    main()
