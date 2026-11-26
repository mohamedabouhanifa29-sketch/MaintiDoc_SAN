
import json
import math
from pathlib import Path

from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from sentence_transformers import CrossEncoder

from qdrant_connection import connect_qdrant


BASE_DIR = Path(__file__).resolve().parent.parent

GROUND_TRUTH_FILE = (
    BASE_DIR / "data" / "evaluation" / "ground_truth.json"
)

OUTPUT_FILE = (
    BASE_DIR / "data" / "evaluation" / "metrics.json"
)


def recall_at_k(ranking, relevance, k=5):
    relevant = {
        ref for ref, grade in relevance.items()
        if grade > 0
    }

    if not relevant:
        return 0.0

    retrieved = set(ranking[:k])

    return len(relevant & retrieved) / len(relevant)


def mrr_at_k(ranking, relevance, k=10):
    for rank, ref in enumerate(ranking[:k], start=1):
        if relevance.get(ref, 0) > 0:
            return 1.0 / rank

    return 0.0


def ndcg_at_k(ranking, relevance, k=5):
    def dcg(grades):
        return sum(
            (2 ** grade - 1) / math.log2(i + 2)
            for i, grade in enumerate(grades)
        )

    actual = [
        relevance.get(ref, 0)
        for ref in ranking[:k]
    ]

    ideal = sorted(
        relevance.values(),
        reverse=True
    )[:k]

    ideal_score = dcg(ideal)

    if ideal_score == 0:
        return 0.0

    return dcg(actual) / ideal_score


def evaluate_ranking(ranking, relevance):
    return {
        "Recall@5": recall_at_k(ranking, relevance),
        "MRR@10": mrr_at_k(ranking, relevance),
        "nDCG@5": ndcg_at_k(ranking, relevance),
    }


def main():
    data = json.loads(
        GROUND_TRUTH_FILE.read_text(encoding="utf-8")
    )

    print("Connexion a Qdrant...")
    client = connect_qdrant()

    print("Chargement BGE-M3...")
    bge = HuggingFaceEmbedding(
        model_name="BAAI/bge-m3",
        device="cpu"
    )

    print("Chargement du reranker...")
    reranker = CrossEncoder(
        "BAAI/bge-reranker-v2-m3",
        device="cpu",
        max_length=512
    )

    results = []

    for test in data["questions"]:
        question = test["question"]
        relevance = test["relevance"]

        query_vector = bge.get_query_embedding(question)

        response = client.query_points(
            collection_name="maintidoc_text",
            query=query_vector,
            limit=10,
            with_payload=True
        )

        candidates = response.points

        initial_ranking = [
            (p.payload or {}).get("element_id")
            for p in candidates
        ]

        pairs = [
            (
                question,
                str((p.payload or {}).get("content", ""))
            )
            for p in candidates
        ]

        scores = reranker.predict(
            pairs,
            batch_size=2,
            show_progress_bar=False
        ) if pairs else []

        ranked = sorted(
            zip(candidates, scores),
            key=lambda x: float(x[1]),
            reverse=True
        )

        reranked_ranking = [
            (p.payload or {}).get("element_id")
            for p, score in ranked
        ]

        before = evaluate_ranking(
            initial_ranking, relevance
        )

        after = evaluate_ranking(
            reranked_ranking, relevance
        )

        print("\n" + "=" * 60)
        print("QUESTION :", question)
        print("=" * 60)
        print("BGE-M3 :", before)
        print("Reranker :", after)

        results.append({
            "id": test["id"],
            "question": question,
            "initial_ranking": initial_ranking,
            "reranked_ranking": reranked_ranking,
            "before": before,
            "after": after
        })

    OUTPUT_FILE.write_text(
        json.dumps(
            results,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    print("\nResultats sauvegardes :", OUTPUT_FILE)


if __name__ == "__main__":
    main()
