"""Compare la tete reranker candidate a la baseline sur une question non entrainee.

Demonstration pedagogique uniquement: un seul exemple de validation.
Aucun changement de modele en production.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import torch
from sentence_transformers import CrossEncoder

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "rag"))
from compute_metrics import evaluate_ranking
from qdrant_connection import connect_qdrant

GT = ROOT / "data/evaluation/ground_truth.json"
RESULTS = ROOT / "data/evaluation/metrics.json"
CANDIDATE = ROOT / "models/reranker_candidate_head.pt"
OUT = ROOT / "data/evaluation/finetune_heldout_comparison.json"


def main():
    questions = json.loads(GT.read_text(encoding="utf-8"))["questions"]
    heldout = questions[-1]
    assert heldout["id"] not in {q["id"] for q in questions[:-1]}
    stored_rankings = json.loads(RESULTS.read_text(encoding="utf-8"))
    first = next(x for x in stored_rankings if x["id"] == heldout["id"])
    ids = first["initial_ranking"]

    client = connect_qdrant()
    points, offset = client.scroll("maintidoc_text", limit=100, with_payload=True)
    while offset is not None:
        batch, offset = client.scroll(
            "maintidoc_text", limit=100, offset=offset, with_payload=True
        )
        points.extend(batch)
    corpus = {p.payload["element_id"]: p.payload.get("content", "") for p in points}
    missing = [element_id for element_id in ids if element_id not in corpus]
    if missing:
        raise ValueError("Candidats introuvables: " + str(missing))
    passages = [str(corpus[element_id])[:1200] for element_id in ids]
    pairs = [(heldout["question"], passage) for passage in passages]
    encoder = CrossEncoder("BAAI/bge-reranker-v2-m3", device="cpu", max_length=192)
    model = encoder.model

    print("Score baseline sur held-out...", flush=True)
    baseline_scores = [float(s) for s in encoder.predict(
        pairs, batch_size=2, show_progress_bar=False
    )]

    # Cette copie ne concerne que les poids legers de la tete de classification.
    head_weights = torch.load(CANDIDATE, map_location="cpu", weights_only=True)
    encoder.model.classifier.load_state_dict(head_weights, strict=True)
    print("Score du candidat sur held-out...", flush=True)
    candidate_scores = [float(s) for s in encoder.predict(
        pairs, batch_size=2, show_progress_bar=False
    )]

    def ranking(scores):
        return [item for item, _ in sorted(
            zip(ids, scores), key=lambda x: x[1], reverse=True
        )]

    before, after = ranking(baseline_scores), ranking(candidate_scores)
    ref = heldout["relevance"]
    baseline = evaluate_ranking(before, ref)
    candidate = evaluate_ranking(after, ref)
    delta = {metric: round(candidate[metric] - baseline[metric], 6)
             for metric in baseline}
    report = {
        "status": "EVALUATED_SINGLE_HELD_OUT_QUESTION",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "heldout_question_id": heldout["id"],
        "training_question_ids": [q["id"] for q in questions[:-1]],
        "candidate_count": len(ids),
        "baseline_metrics": baseline,
        "candidate_metrics": candidate,
        "metric_deltas": delta,
        "baseline_ranking": before,
        "candidate_ranking": after,
        "candidate_promoted": False,
        "warning": "Une seule requete de validation; comparaison exploratoire, non generalisable.",
    }
    OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"baseline": baseline, "candidate": candidate, "deltas": delta},
                     ensure_ascii=False, indent=2))
    print("Rapport :", OUT)


if __name__ == "__main__":
    main()
