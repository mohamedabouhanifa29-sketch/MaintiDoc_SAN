
import os
from qdrant_client import QdrantClient

QDRANT_URL = os.environ.get("QDRANT_URL", "http://localhost:6333")


def connect_qdrant():
    """Creer une connexion au serveur Qdrant."""

    client = QdrantClient(
        url=QDRANT_URL,
        timeout=60
    )

    return client


def main():
    print("Connexion a Qdrant...")

    client = connect_qdrant()

    collections = client.get_collections().collections

    print("Connexion Qdrant reussie !")
    print("Collections existantes :", len(collections))

    for collection in collections:
        print("-", collection.name)


if __name__ == "__main__":
    main()
