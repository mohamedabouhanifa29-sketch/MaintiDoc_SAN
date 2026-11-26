"""Evaluation exploratoire sur 17 questions, labels NON verifies humainement."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from sentence_transformers import CrossEncoder

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "rag"))
from compute_metrics import evaluate_ranking
from qdrant_connection import connect_qdrant

IN = ROOT / "data/evaluation/weak_relevance_questions.json"
OUT = ROOT / "data/evaluation/weak_relevance_metrics.json"
METRICS = ("Recall@5", "MRR@10", "nDCG@5")


def mean(values):
    return {key: round(sum(x[key] for x in values) / len(values), 4)
            for key in METRICS}


def main():
    data = json.loads(IN.read_text(encoding="utf-8"))
    if data["human_validated"] is not False or data["status"] != "WEAK_LABELS_UNREVIEWED":
        raise RuntimeError("Jeu exploratoire inattendu")
    client = connect_qdrant()
    bge = HuggingFaceEmbedding(model_name="BAAI/bge-m3", device="cpu")
    reranker = CrossEncoder("BAAI/bge-reranker-v2-m3", device="cpu", max_length=512)

    items, all_before, all_after = [], [], []
    for q in data["questions"]:
        vec = bge.get_query_embedding(q["question"])
        points = client.query_points(
            collection_name="maintidoc_active_text", query=vec,
            limit=10, with_payload=True
        ).points
        initial_ids = [p.payload["element_id"] for p in points]
        scores = reranker.predict(
            [(q["question"], str(p.payload.get("content", ""))) for p in points],
            batch_size=2, show_progress_bar=False
        ) if points else []
        ranked_ids = [element_id for element_id, score in sorted(
            zip(initial_ids, scores), key=lambda x: float(x[1]), reverse=True)]
        before = evaluate_ranking(initial_ids, q["relevance"])
        after = evaluate_ranking(ranked_ids, q["relevance"])
        all_before.append(before)
        all_after.append(after)
        items.append({"id": q["id"], "initial_ids": initial_ids,
                      "reranked_ids": ranked_ids, "dense": before, "rerank": after})
        print(q["id"], "nDCG@5:", round(before["nDCG@5"], 3),
              "->", round(after["nDCG@5"], 3), flush=True)

    before = mean(all_before)
    after = mean(all_after)
    report = {
        "status": "EXPLORATORY_ONLY",
        "human_validated": False,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "questions_count": len(items),
        "dense_mean": before,
        "reranked_mean": after,
        "deltas": {key: round(after[key] - before[key], 4) for key in METRICS},
        "queries": items,
        "warning": "Ces etiquettes sont faibles et non expertisées. Ne pas presenter ces chiffres comme un benchmark fiable.",
    }
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("EVALUATION EXPLORATOIRE :", json.dumps({
        "questions_count": len(items), "dense": before, "rerank": after
    }))
    print("Rapport :", OUT)


if __name__ == "__main__":
    main()
