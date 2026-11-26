
import json
import uuid
from pathlib import Path

import numpy as np
from qdrant_client import models

from qdrant_connection import connect_qdrant


BASE_DIR = Path(__file__).resolve().parent.parent

IMAGE_DIR = BASE_DIR / "data" / "indexes" / "images"

COLLECTION = "maintidoc_images"
VECTOR_SIZE = 512


def load_images():
    vectors = np.load(
        IMAGE_DIR / "vectors.npy",
        allow_pickle=False
    )

    metadata = json.loads(
        (IMAGE_DIR / "metadata.json").read_text(
            encoding="utf-8"
        )
    )

    if vectors.ndim != 2 or vectors.shape[1] != VECTOR_SIZE:
        raise ValueError("Dimensions CLIP incorrectes.")

    if len(vectors) != len(metadata):
        raise ValueError(
            "Nombre de vecteurs et metadonnees different."
        )

    if not np.isfinite(vectors).all():
        raise ValueError("Vecteurs invalides detectes.")

    return vectors, metadata


def migrate_images():
    print("Connexion a Qdrant...")
    client = connect_qdrant()

    if not client.collection_exists(COLLECTION):
        raise RuntimeError(
            "Collection absente. Lance create_collections.py."
        )

    vectors, metadata = load_images()

    print(f"Images a migrer : {len(vectors)}")

    points = []

    for vector, item in zip(vectors, metadata):

        # Identifiant stable pour eviter les doublons
        point_id = str(
            uuid.uuid5(
                uuid.NAMESPACE_URL,
                f"{COLLECTION}:{item['source']}:{item['element_id']}"
            )
        )

        point = models.PointStruct(
            id=point_id,
            vector=vector.astype("float32").tolist(),
            payload={
                "element_id": item["element_id"],
                "page": item["page"],
                "source": item["source"],
                "path": item["path"],
                "type": "image",
                "embedding_model": "ViT-B-32/openai",
            },
        )

        points.append(point)

    if points:
        client.upsert(
            collection_name=COLLECTION,
            points=points,
            wait=True,
        )

    info = client.get_collection(COLLECTION)

    print("\n=== MIGRATION TERMINEE ===")
    print("Images transferees :", len(points))
    print("Points dans Qdrant :", info.points_count)
    print("Collection :", COLLECTION)


if __name__ == "__main__":
    migrate_images()
