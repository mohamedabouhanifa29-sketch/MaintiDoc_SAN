
from llama_index.embeddings.huggingface import HuggingFaceEmbedding

from qdrant_connection import connect_qdrant


COLLECTION = "maintidoc_text"
MODEL_NAME = "BAAI/bge-m3"


def main():
    print("Connexion a Qdrant...")
    client = connect_qdrant()

    if not client.collection_exists(COLLECTION):
        raise RuntimeError(
            "Collection maintidoc_text introuvable."
        )

    print("Chargement du modele BGE-M3...")
    embedding_model = HuggingFaceEmbedding(
        model_name=MODEL_NAME,
        device="cpu",
    )

    print("Moteur de recherche pret.")

    while True:
        question = input(
            "\nQuestion (ou 'quit') : "
        ).strip()

        if question.lower() in ("quit", "exit", "q"):
            print("Fin de la recherche.")
            break

        if not question:
            continue

        # Transformer la question en vecteur
        query_vector = embedding_model.get_query_embedding(
            question
        )

        if len(query_vector) != 1024:
            raise ValueError(
                "Dimensions du vecteur incorrectes."
            )

        # Effectuer la recherche dans Qdrant
        response = client.query_points(
            collection_name=COLLECTION,
            query=query_vector,
            limit=5,
            with_payload=True,
        )

        print("\n=== RESULTATS QDRANT ===")

        if not response.points:
            print("Aucun passage trouve.")
            continue

        for rank, point in enumerate(
            response.points, start=1
        ):
            payload = point.payload or {}

            print(f"\n--- RESULTAT {rank} ---")
            print(f"Score : {point.score:.4f}")
            print(f"Page : {payload.get('page', '?')}")
            print(
                "Element :",
                payload.get("element_id", "?")
            )
            print(
                "Source :",
                payload.get("source", "?")
            )

            content = payload.get("content", "")

            print("Contenu :")
            print(str(content)[:900])


if __name__ == "__main__":
    main()
