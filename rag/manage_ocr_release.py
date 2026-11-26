"""Publication OCR securisee : preflight, approbation explicite et rollback.

Ne jamais activer le candidat sans revue humaine des images et preuve de
non-regression. Aucune execution SAN reelle.
"""
import argparse
import hashlib
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from filelock import FileLock
from qdrant_client import models

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "rag"))
from agents.ocr_review import source_entries, read_reviews, approved_transcriptions
from qdrant_connection import connect_qdrant
from qdrant_version_pin import pin_collections
from stage_approved_ocr import prepare_entries, source_digest

STAGE = ROOT / "data/evaluation/ocr_staging_candidate.json"
METRICS = ROOT / "data/evaluation/ocr_candidate_metrics.json"
PROBES = ROOT / "data/evaluation/ocr_specific_retrieval.json"
JOURNAL_DIR = ROOT / "data/evaluation/release_journal"
ALIASES = {"text": "maintidoc_active_text", "images": "maintidoc_active_images"}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def latest_reviews():
    reviews = {}
    for record in read_reviews():
        reviews[record["element_id"]] = record
    return reviews


def candidate_status(client):
    stage = load(STAGE)
    source = stage["source"]
    candidate = stage["candidate"]
    approved = prepare_entries()
    images = source_entries()
    reviews = latest_reviews()
    blockers = []
    if stage.get("mode") != "CANDIDATE_CREATED":
        blockers.append("Index OCR candidat non construit.")
    if set(images) - set(reviews):
        blockers.append("Images non revues : " +
                        ", ".join(sorted(set(images) - set(reviews))))
    for element_id, row in reviews.items():
        if element_id not in images:
            continue
        actual_hash = hashlib.sha256(images[element_id]["path"].read_bytes()).hexdigest()
        if actual_hash != row.get("image_sha256"):
            blockers.append("Empreinte image changee depuis la revue : " + element_id)
    if not approved:
        blockers.append("Aucune transcription approuvee.")
    if source_digest(approved, source) != candidate["text"].removeprefix("maintidoc_stage_text_"):
        blockers.append("Index candidat obsolete par rapport aux revisions humaines.")
    for category, dimension in (("text", 1024), ("images", 512)):
        name = candidate[category]
        if not client.collection_exists(name):
            blockers.append("Collection candidate absente : " + name)
            continue
        params = client.get_collection(name).config.params.vectors
        if isinstance(params, dict) or params.size != dimension:
            blockers.append("Dimension de vecteurs incorrecte : " + name)
        count = client.count(name, exact=True).count
        expected = client.count(source[category], exact=True).count
        if category == "text":
            expected += len(approved)
        if count != expected:
            blockers.append(f"Nombre de vecteurs {name}: {count} au lieu de {expected}.")
    # Controle du texte approuve et de sa provenance, pas seulement du nombre.
    if client.collection_exists(candidate["text"]):
        expected_ocr = {row["element_id"]: row for row in approved}
        actual_ocr = {}
        offset = None
        while True:
            points, offset = client.scroll(
                collection_name=candidate["text"], offset=offset, limit=64,
                with_payload=True, with_vectors=False)
            for point in points:
                payload = point.payload or {}
                if payload.get("type") == "ocr_verified":
                    actual_ocr[payload.get("element_id")] = payload
            if offset is None:
                break
        if set(actual_ocr) != set(expected_ocr):
            blockers.append("OCR candidat et OCR approuves : liste differente.")
        for element_id in set(actual_ocr) & set(expected_ocr):
            actual = actual_ocr[element_id]
            expected = expected_ocr[element_id]
            for key in ("content", "image_sha256", "reviewed_by",
                        "reviewed_at_utc", "page", "source"):
                if actual.get(key) != expected.get(key):
                    blockers.append(f"Metadonnee OCR incoherente : {element_id}/{key}.")
    if METRICS.exists():
        metric_report = load(METRICS)
        if (metric_report.get("candidate_collection") != candidate["text"]
                or metric_report.get("production_collection") != source["text"]
                or metric_report.get("questions_count", 0) < 4):
            blockers.append("Benchmark OCR non associe au candidat actuel.")
        else:
            for key, delta in metric_report.get("delta", {}).items():
                if float(delta) < -0.000001:
                    blockers.append("Regression sur " + key)
    else:
        blockers.append("Benchmark OCR manquant.")
    if PROBES.exists():
        probes = load(PROBES)
        if (probes.get("candidate_collection") != candidate["text"]
                or probes.get("production_collection") != source["text"]
                or probes.get("production_aliases_unchanged") is not True
                or probes.get("found_in_top_10", 0) < 1):
            blockers.append("Sondes OCR specifiques insuffisantes ou perimees.")
    else:
        blockers.append("Sondes OCR non realisees.")
    pinned = pin_collections(client)
    if pinned["text"] != source["text"] or pinned["images"] != source["images"]:
        blockers.append("La paire de production a change ; promotion interdite.")
    return {"status": "READY_FOR_EXPLICIT_APPROVAL" if not blockers else "BLOCKED",
            "blockers": blockers, "approved": len(approved),
            "images_reviewed": len(set(images) & set(reviews)),
            "images_total": len(images), "source": source,
            "candidate": candidate, "active": pinned}


def assert_aliases(client, mapping):
    existing = {a.alias_name: a.collection_name for a in client.get_aliases().aliases}
    if any(existing.get(alias) != mapping[category]
           for category, alias in ALIASES.items()):
        raise RuntimeError("Alias Qdrant inattendus : arret securise.")


def swap(client, old_pair, new_pair):
    assert_aliases(client, old_pair)
    operations = []
    for category, alias in ALIASES.items():
        operations += [
            models.DeleteAliasOperation(delete_alias=models.DeleteAlias(alias_name=alias)),
            models.CreateAliasOperation(create_alias=models.CreateAlias(
                alias_name=alias, collection_name=new_pair[category])),
        ]
    client.update_collection_aliases(change_aliases_operations=operations)
    assert_aliases(client, new_pair)


def journal(data):
    JOURNAL_DIR.mkdir(parents=True, exist_ok=True)
    path = JOURNAL_DIR / ("ocr_release_" + data["id"] + ".json")
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--promote", action="store_true",
                        help="Bascule les alias apres controle et confirmation interactive")
    parser.add_argument("--rollback", metavar="JOURNAL_ID",
                        help="Restaure les alias depuis une publication documentee")
    args = parser.parse_args()
    client = connect_qdrant()
    with FileLock(str(JOURNAL_DIR.parent / "ocr_release.lock"), timeout=10):
        if args.rollback:
            identifier = args.rollback
            if not identifier.startswith("ocr_release_") and len(identifier) != 32:
                raise RuntimeError("Identifiant de journal invalide.")
            identifier = identifier.removeprefix("ocr_release_")
            if not all(c in "0123456789abcdef" for c in identifier) or len(identifier) != 32:
                raise RuntimeError("Identifiant de journal invalide.")
            path = JOURNAL_DIR / ("ocr_release_" + identifier + ".json")
            record = load(path)
            if record.get("status") != "COMMITTED":
                raise RuntimeError("Journal non publiable en rollback.")
            print("Rollback de :", record["to"], "vers", record["from"])
            if input("Confirmer en tapant ROLLBACK OCR : ").strip() != "ROLLBACK OCR":
                raise RuntimeError("Confirmation manquante.")
            swap(client, record["to"], record["from"])
            record["status"] = "ROLLED_BACK"
            record["rolled_back_at_utc"] = datetime.now(timezone.utc).isoformat()
            journal(record)
            print("Retour arriere effectue.")
            return
        result = candidate_status(client)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if not args.promote:
            return
        if result["status"] != "READY_FOR_EXPLICIT_APPROVAL":
            raise RuntimeError("Publication impossible : preflight bloque.")
        print("CONFIRMATION DU SUPERVISEUR REQUISE. Aucune operation SAN reelle.")
        if input("Taper exactement PUBLIER OCR : ").strip() != "PUBLIER OCR":
            raise RuntimeError("Confirmation manquante.")
        # Refuser une modification concurrente du corpus ou des revues.
        updated = candidate_status(client)
        if updated != result:
            raise RuntimeError("Etat du preflight modifie ; recommencer.")
        record = {
            "id": uuid.uuid4().hex,
            "status": "PREPARED",
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "from": {k: result["source"][k] for k in ALIASES},
            "to": result["candidate"],
            "approved_count": result["approved"],
            "explicit_operator_confirmation": True,
        }
        journal(record)
        try:
            swap(client, record["from"], record["to"])
            record["status"] = "COMMITTED"
        except Exception:
            record["status"] = "VERIFY_MANUALLY"
            raise
        finally:
            journal(record)
        print("Index OCR publie. Journal :", record["id"])


if __name__ == "__main__":
    main()
