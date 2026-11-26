
from qdrant_client import models

from qdrant_connection import connect_qdrant


# Configuration des collections
COLLECTIONS = {
    "maintidoc_text": 1024,
    "maintidoc_images": 512,
}


def create_collections(client):
    """Creer les collections si elles n'existent pas."""

    for name, dimension in COLLECTIONS.items():

        if client.collection_exists(name):
            print(f"Collection deja existante : {name}")
            continue

        client.create_collection(
            collection_name=name,
            vectors_config=models.VectorParams(
                size=dimension,
                distance=models.Distance.COSINE,
            ),
        )

        print(f"Collection creee : {name}")
        print(f"Dimensions : {dimension}")
        print("Distance : COSINE")


def main():
    print("Connexion a Qdrant...")

    client = connect_qdrant()

    create_collections(client)

    print("\n=== COLLECTIONS MAINTIDOC ===")

    for collection in client.get_collections().collections:
        print(f"- {collection.name}")

    print("\nVerification terminee.")


if __name__ == "__main__":
    main()
