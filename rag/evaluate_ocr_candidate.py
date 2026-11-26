"""Read-only OCR candidate benchmark against 4 hand-annotated questions."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "rag"))
from compare_staging_metrics import (
    load_json, get_candidates, evaluate_candidates, average_metrics,
)
from qdrant_connection import connect_qdrant
from sentence_transformers import CrossEncoder
from llama_index.embeddings.huggingface import HuggingFaceEmbedding

STAGE = ROOT / "data/evaluation/ocr_staging_candidate.json"
OUT = ROOT / "data/evaluation/ocr_candidate_metrics.json"
GT = ROOT / "data/evaluation/ground_truth.json"


def main():
    stage = load_json(STAGE)
    if stage.get("mode") != "CANDIDATE_CREATED":
        raise RuntimeError("No confirmed OCR candidate")
    questions = load_json(GT)["questions"]
    if len(questions) < 4:
        raise RuntimeError("Insufficient reference questions")
    client = connect_qdrant()
    source = stage["source"]["text"]
    candidate = stage["candidate"]["text"]
    bge = HuggingFaceEmbedding(model_name="BAAI/bge-m3", device="cpu")
    reranker = CrossEncoder("BAAI/bge-reranker-v2-m3", device="cpu",
                            max_length=512)
    records = []
    for item in questions:
        vector = bge.get_query_embedding(item["question"])
        ref = evaluate_candidates(item["question"],
              get_candidates(client, source, vector), reranker, item["relevance"])
        cand = evaluate_candidates(item["question"],
              get_candidates(client, candidate, vector), reranker, item["relevance"])
        records.append({"id": item["id"], "production": ref, "candidate": cand})
        print(item["id"], "production", ref["after"], "candidate", cand["after"],
              flush=True)
    prod = average_metrics([r["production"] for r in records], "after")
    cand = average_metrics([r["candidate"] for r in records], "after")
    result = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "questions_count": len(records),
        "production_collection": source,
        "candidate_collection": candidate,
        "production": prod,
        "candidate": cand,
        "delta": {k: round(cand[k] - prod[k], 4) for k in prod},
        "methodological_warning":
            "Four annotated questions; OCR-specific relevance not annotated. "
            "No statistical proof of improvement.",
        "records": records,
        "automatic_production_promotion": False,
    }
    OUT.write_text(json.dumps(result, indent=2, ensure_ascii=False),
                   encoding="utf-8")
    print("OCR candidate benchmark:", OUT, flush=True)


if __name__ == "__main__":
    main()
