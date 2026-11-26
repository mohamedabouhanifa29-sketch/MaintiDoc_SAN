
import json
import statistics
from datetime import datetime, timezone
from pathlib import Path

from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from sentence_transformers import CrossEncoder

from qdrant_connection import connect_qdrant
from compute_metrics import evaluate_ranking


BASE_DIR = Path(__file__).resolve().parent.parent

GROUND_TRUTH_FILE = (
    BASE_DIR / "data/evaluation/ground_truth.json"
)

STAGING_FILE = (
    BASE_DIR / "data/evaluation/staging_indexes.json"
)

VALIDATION_FILE = (
    BASE_DIR / "data/evaluation/staging_validation.json"
)

REPORT_FILE = (
    BASE_DIR / "data/evaluation/staging_metrics_comparison.json"
)

PRODUCTION = "maintidoc_text"

METRICS = ("Recall@5", "MRR@10", "nDCG@5")


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def get_candidates(client, collection, vector):
    response = client.query_points(
        collection_name=collection,
        query=vector,
        limit=10,
        with_payload=True,
    )

    return response.points


def evaluate_candidates(question, candidates, reranker, relevance):
    initial_ranking = [
        (point.payload or {}).get("element_id")
        for point in candidates
    ]

    pairs = [
        (
            question,
            str((point.payload or {}).get("content", "")),
        )
        for point in candidates
    ]

    if pairs:
        scores = reranker.predict(
            pairs,
            batch_size=2,
            show_progress_bar=False,
        )
    else:
        scores = []

    reranked = sorted(
        zip(candidates, scores),
        key=lambda pair: float(pair[1]),
        reverse=True,
    )

    reranked_ranking = [
        (point.payload or {}).get("element_id")
        for point, _ in reranked
    ]

    return {
        "initial_ranking": initial_ranking,
        "reranked_ranking": reranked_ranking,
        "before": evaluate_ranking(
            initial_ranking, relevance
        ),
        "after": evaluate_ranking(
            reranked_ranking, relevance
        ),
    }


def average_metrics(results, stage):
    return {
        metric: round(
            statistics.mean(
                result[stage][metric]
                for result in results
            ),
            4,
        )
        for metric in METRICS
    }


def main():
    ground_truth = load_json(GROUND_TRUTH_FILE)
    staging_report = load_json(STAGING_FILE)
    validation = load_json(VALIDATION_FILE)

    if staging_report.get("status") != "STAGING_READY":
        raise RuntimeError("Staging non pret.")

    if validation.get("status") != "PASS":
        raise RuntimeError("Staging non valide.")

    staging = staging_report["collections"]["text"]

    if not staging.startswith("maintidoc_stage_text_"):
        raise RuntimeError("Collection staging non autorisee.")

    if (
        validation["collections"]["text"]["collection"]
        != staging
    ):
        raise RuntimeError(
            "Rapports staging et validation incoherents."
        )

    questions = ground_truth.get("questions", [])

    if not questions:
        raise ValueError("Aucune question annotee.")

    client = connect_qdrant()

    for collection in (PRODUCTION, staging):
        if not client.collection_exists(collection):
            raise RuntimeError(
                f"Collection absente : {collection}"
            )

    print("Chargement BGE-M3...")
    bge = HuggingFaceEmbedding(
        model_name="BAAI/bge-m3",
        device="cpu",
    )

    print("Chargement BGE Reranker...")
    reranker = CrossEncoder(
        "BAAI/bge-reranker-v2-m3",
        device="cpu",
        max_length=512,
    )

    results = []

    for case in questions:
        question = case["question"]
        relevance = case["relevance"]

        print("\nQuestion :", case["id"])
        print(question)

        # Un meme embedding de question pour
        # les deux collections.
        vector = bge.get_query_embedding(question)

        production_candidates = get_candidates(
            client, PRODUCTION, vector
        )

        staging_candidates = get_candidates(
            client, staging, vector
        )

        production_result = evaluate_candidates(
            question,
            production_candidates,
            reranker,
            relevance,
        )

        staging_result = evaluate_candidates(
            question,
            staging_candidates,
            reranker,
            relevance,
        )

        results.append({
            "id": case["id"],
            "question": question,
            "production": production_result,
            "staging": staging_result,
        })

        print(
            "Production :",
            production_result["after"],
        )
        print(
            "Staging :",
            staging_result["after"],
        )

    production_before = average_metrics(
        [r["production"] for r in results],
        "before",
    )

    production_after = average_metrics(
        [r["production"] for r in results],
        "after",
    )

    staging_before = average_metrics(
        [r["staging"] for r in results],
        "before",
    )

    staging_after = average_metrics(
        [r["staging"] for r in results],
        "after",
    )

    delta = {
        metric: round(
            staging_after[metric]
            - production_after[metric],
            4,
        )
        for metric in METRICS
    }

    report = {
        "timestamp_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "dataset": ground_truth.get("dataset_name"),
        "dataset_version": ground_truth.get("version"),
        "questions_count": len(results),
        "production_collection": PRODUCTION,
        "staging_collection": staging,
        "production_before": production_before,
        "production_after": production_after,
        "staging_before": staging_before,
        "staging_after": staging_after,
        "delta_staging_vs_production": delta,
        "cases": results,
        "production_modified": False,
    }

    REPORT_FILE.parent.mkdir(
        parents=True, exist_ok=True,
    )

    REPORT_FILE.write_text(
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print("\n" + "=" * 55)
    print("BILAN QUANTITATIF")
    print("=" * 55)

    for metric in METRICS:
        print(
            f"{metric}: "
            f"production={production_after[metric]:.4f} "
            f"staging={staging_after[metric]:.4f} "
            f"delta={delta[metric]:+.4f}"
        )

    print("\nRapport :", REPORT_FILE)
    print("Collections de production non modifiees.")


if __name__ == "__main__":
    main()
