"""Publie les evaluations exploratoires et hold-out sur MLflow local."""
import json
import time
from pathlib import Path

from publish_metrics_mlflow import request, TRACKING_URL

ROOT = Path(__file__).resolve().parent.parent
EVAL = ROOT / "data/evaluation"


def publish(experiment_id, run_name, before, after, count, human_validated):
    info = request("runs/create", {
        "experiment_id": experiment_id,
        "run_name": run_name,
        "tags": [
            {"key": "human_validated", "value": str(human_validated).lower()},
            {"key": "evaluation_type", "value": "exploratory" if not human_validated else "validated"},
        ],
    })
    run_id = info["run"]["info"]["run_id"]
    timestamp = int(time.time() * 1000)
    metrics = []
    for prefix, values in (("before", before), ("after", after)):
        for key, value in values.items():
            metrics.append({
                "key": f"{prefix}_{key.replace('@', '_at_')}",
                "value": float(value), "timestamp": timestamp, "step": 0,
            })
    metrics.append({"key": "questions_count", "value": count,
                    "timestamp": timestamp, "step": 0})
    request("runs/log-batch", {"run_id": run_id, "metrics": metrics})
    request("runs/update", {"run_id": run_id, "status": "FINISHED"})
    print("[PASS] MLflow", run_name, run_id)


def main():
    experiment = request("experiments/get-by-name", {
        "experiment_name": "MaintiDoc-RAG-SAN"
    })
    experiment_id = experiment["experiment"]["experiment_id"]
    weak = json.loads((EVAL / "weak_relevance_metrics.json").read_text(encoding="utf-8"))
    if weak.get("human_validated") is not False:
        raise RuntimeError("Validation du jeu exploratoire incorrecte")
    publish(experiment_id, "exploratory_17_questions",
            weak["dense_mean"], weak["reranked_mean"],
            weak["questions_count"], False)
    heldout = json.loads((EVAL / "finetune_heldout_comparison.json").read_text(encoding="utf-8"))
    publish(experiment_id, "head_finetuning_holdout_1_question",
            heldout["baseline_metrics"], heldout["candidate_metrics"], 1, False)
    print("UI :", TRACKING_URL)
    print("ATTENTION : labels exploratoires, non generalisables.")


if __name__ == "__main__":
    main()
