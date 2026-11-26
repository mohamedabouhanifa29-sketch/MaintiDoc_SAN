"""Evaluation ciblée de la recuperation du schema OCR approuve (sans promotion).

Questions de sondage derivees de FIG-01, PAS un jeu annote par un expert.
Mesure le rang de la transcription dans Qdrant et compare au corpus actif.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "rag"))
from agents.ocr_review import approved_transcriptions
from qdrant_connection import connect_qdrant
from qdrant_version_pin import pin_collections
from llama_index.embeddings.huggingface import HuggingFaceEmbedding

REPORT = ROOT / "data/evaluation/ocr_specific_retrieval.json"
STAGE = ROOT / "data/evaluation/ocr_staging_candidate.json"
QUESTIONS = (
    "Sur la figure FIG-01, quels sont les deux fabrics Fibre Channel ?",
    "Quel est le role des controleurs A et B dans le schema logique du SAN ?",
    "Dans la figure FIG-01, quels elements sont associes a la supervision et aux alertes ?",
)
TARGET = "P002-IMAGE-1-OCR"


def find_rank(points, target):
    return next((i for i, p in enumerate(points, 1)
                 if (p.payload or {}).get("element_id") == target), None)


def main():
    approved = {r["element_id"] for r in approved_transcriptions()}
    if "P002-IMAGE-1" not in approved:
        raise RuntimeError("FIG-01 n'a plus de validation OCR humaine.")
    stage = json.loads(STAGE.read_text(encoding="utf-8"))
    if stage.get("mode") != "CANDIDATE_CREATED":
        raise RuntimeError("Index OCR candidat non valide.")
    client = connect_qdrant()
    source = pin_collections(client)
    if source["text"] != stage["source"]["text"]:
        raise RuntimeError("La production a change depuis le staging.")
    candidate = stage["candidate"]["text"]
    if client.count(candidate, exact=True).count < 19:
        raise RuntimeError("Index candidat incomplet.")
    embedder = HuggingFaceEmbedding(model_name="BAAI/bge-m3", device="cpu")
    results = []
    for question in QUESTIONS:
        vector = embedder.get_query_embedding(question)
        prod = client.query_points(collection_name=source["text"], query=vector,
                                   limit=10, with_payload=True).points
        cand = client.query_points(collection_name=candidate, query=vector,
                                   limit=10, with_payload=True).points
        item = {
            "question": question,
            "production_top_3": [(p.payload or {}).get("element_id") for p in prod[:3]],
            "candidate_top_3": [(p.payload or {}).get("element_id") for p in cand[:3]],
            "verified_ocr_rank_in_candidate_top_10": find_rank(cand, TARGET),
            "candidate_contains_verified_ocr": find_rank(cand, TARGET) is not None,
        }
        print(json.dumps(item, ensure_ascii=False), flush=True)
        results.append(item)
    report = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "kind": "exploratory_ocr_specific_probes",
        "number_questions": len(results),
        "target_ocr": TARGET,
        "candidate_collection": candidate,
        "production_collection": source["text"],
        "results": results,
        "found_in_top_10": sum(r["candidate_contains_verified_ocr"] for r in results),
        "production_aliases_unchanged": pin_collections(client) == source,
        "human_annotation_required": True,
        "not_a_certified_metric": True,
        "production_promotion_performed": False,
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2),
                      encoding="utf-8")
    print("Rapport OCR spécifique :", REPORT, flush=True)


if __name__ == "__main__":
    main()
