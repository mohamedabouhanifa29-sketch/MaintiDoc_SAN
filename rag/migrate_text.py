
import uuid
import numpy as np

from pathlib import Path

from llama_index.core import StorageContext
from qdrant_client import models

from qdrant_connection import connect_qdrant


BASE_DIR = Path(__file__).resolve().parent.parent

INDEX_DIR = BASE_DIR / "data" / "indexes" / "text"

COLLECTION = "maintidoc_text"
VECTOR_SIZE = 1024


def load_text_index():
    """Charger les embeddings existants sans BGE-M3."""

    if not INDEX_DIR.exists():
        raise FileNotFoundError(
            "Index textuel introuvable."
        )

    storage = StorageContext.from_defaults(
        persist_dir=str(INDEX_DIR)
    )

    vector_store = storage.vector_stores["default"]
    embeddings = vector_store.data.embedding_dict # type: ignore

    if not embeddings:
        raise ValueError("Aucun embedding trouve.")

    return storage, embeddings


def migrate_text():
    print("Connexion a Qdrant...")
    client = connect_qdrant()

    if not client.collection_exists(COLLECTION):
        raise RuntimeError(
            "Collection absente : maintidoc_text"
        )

    print("Chargement de l'index LlamaIndex...")

    storage, embeddings = load_text_index()

    print("Vecteurs a migrer :", len(embeddings))

    points = []

    for node_id, embedding in embeddings.items():

        vector = np.asarray(
            embedding,
            dtype=np.float32
        )

        if vector.shape != (VECTOR_SIZE,):
            raise ValueError(
                f"Dimensions incorrectes : {node_id}"
            )

        if not np.isfinite(vector).all():
            raise ValueError(
                f"Valeurs non finies : {node_id}"
            )

        node = storage.docstore.get_node(node_id)

        metadata = node.metadata

        point_id = str(
            uuid.uuid5(
                uuid.NAMESPACE_URL,
                f"{COLLECTION}:{node_id}"
            )
        )

        payload = {
            "node_id": node_id,
            "element_id": metadata.get("element_id"),
            "page": metadata.get("page"),
            "source": metadata.get("source"),
            "type": metadata.get("type"),
            "content": node.get_content(
                metadata_mode="none" # type: ignore
            ),
            "embedding_model": "BAAI/bge-m3",
        }

        points.append(
            models.PointStruct(
                id=point_id,
                vector=vector.tolist(),
                payload=payload,
            )
        )

    if points:
        client.upsert(
            collection_name=COLLECTION,
            points=points,
            wait=True,
        )

    count = client.count(
        collection_name=COLLECTION,
        exact=True
    ).count

    print("\n=== MIGRATION TEXTUELLE TERMINEE ===")
    print("Vecteurs transferes :", len(points))
    print("Points dans Qdrant :", count)
    print("Collection :", COLLECTION)


if __name__ == "__main__":
    migrate_text()
