
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from sentence_transformers import CrossEncoder

from qdrant_connection import connect_qdrant


QUESTIONS = [
    "Que signifie l'alarme AL-01 sur le SAN-LAB 2000 ?",
    "Que signifie l'alarme AL-02 ?",
    "Quelles sont les règles de validation humaine ?",
    "Comment fonctionne le multipathing Fibre Channel ?",
    "Que faire lorsqu'un volume devient indisponible ?",
]


def main():
    print("Connexion a Qdrant...")
    client = connect_qdrant()

    print("Chargement de BGE-M3...")
    embedding_model = HuggingFaceEmbedding(
        model_name="BAAI/bge-m3",
        device="cpu",
    )

    print("Chargement du reranker...")
    reranker = CrossEncoder(
        "BAAI/bge-reranker-v2-m3",
        device="cpu",
        max_length=512,
    )

    for question in QUESTIONS:
        print("\n" + "=" * 65)
        print("QUESTION :", question)

        query_vector = embedding_model.get_query_embedding(
            question
        )

        response = client.query_points(
            collection_name="maintidoc_text",
            query=query_vector,
            limit=10,
            with_payload=True,
        )

        candidates = response.points

        if not candidates:
            print("Aucun resultat.")
            continue

        pairs = [
            (
                question,
                str((point.payload or {}).get("content", ""))
            )
            for point in candidates
        ]

        scores = reranker.predict(
            pairs,
            batch_size=2,
            show_progress_bar=False,
        )

        ranked = sorted(
            zip(candidates, scores),
            key=lambda item: float(item[1]),
            reverse=True,
        )

        print("\nTOP 3 INITIAL BGE-M3")

        for rank, point in enumerate(candidates[:3], 1):
            payload = point.payload or {}
            print(
                f"{rank}. {payload.get('element_id')} "
                f"| Page {payload.get('page')}"
            )

        print("\nTOP 3 APRES RERANKING")

        for rank, (point, score) in enumerate(ranked[:3], 1):
            payload = point.payload or {}

            print(
                f"{rank}. {payload.get('element_id')} "
                f"| Page {payload.get('page')} "
                f"| Score {float(score):.4f}"
            )


if __name__ == "__main__":
    main()
