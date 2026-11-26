
from pathlib import Path

import torch
import open_clip

from qdrant_connection import connect_qdrant


BASE_DIR = Path(__file__).resolve().parent.parent

COLLECTION = "maintidoc_images"
MODEL_NAME = "ViT-B-32"
PRETRAINED = "openai"


def load_clip():
    """Charger CLIP avec la configuration utilisee pour l'indexation."""

    device = "cuda" if torch.cuda.is_available() else "cpu"

    print(f"Chargement de CLIP sur {device}...")

    model, _, _ = open_clip.create_model_and_transforms(
        MODEL_NAME,
        pretrained=PRETRAINED,
        device=device,
    )

    model.eval()

    tokenizer = open_clip.get_tokenizer(MODEL_NAME)

    return model, tokenizer, device


def search_images(client, model, tokenizer, device, question):
    """Encoder une description et rechercher dans Qdrant."""

    tokens = tokenizer([question]).to(device)

    with torch.no_grad():
        vector = model.encode_text(tokens)
        vector = vector / vector.norm(
            dim=-1,
            keepdim=True
        )

    query_vector = vector.cpu().numpy()[0].tolist()

    if len(query_vector) != 512:
        raise ValueError("Dimensions CLIP incorrectes.")

    response = client.query_points(
        collection_name=COLLECTION,
        query=query_vector,
        limit=3,
        with_payload=True,
    )

    return response.points


def main():
    print("Connexion a Qdrant...")
    client = connect_qdrant()

    if not client.collection_exists(COLLECTION):
        raise RuntimeError(
            "Collection maintidoc_images introuvable."
        )

    model, tokenizer, device = load_clip()

    print("Recherche visuelle prete.")

    while True:
        question = input(
            "\nDescription visuelle (ou 'quit') : "
        ).strip()

        if question.lower() in ("quit", "exit", "q"):
            break

        if not question:
            continue

        results = search_images(
            client,
            model,
            tokenizer,
            device,
            question,
        )

        print("\n=== RESULTATS VISUELS QDRANT ===")

        for rank, point in enumerate(results, 1):
            payload = point.payload or {}

            image_path = BASE_DIR / payload.get("path", "")

            print(f"\n--- RESULTAT {rank} ---")
            print(f"Score : {point.score:.4f}")
            print(f"Page : {payload.get('page')}")
            print(f"Element : {payload.get('element_id')}")
            print(f"Source : {payload.get('source')}")
            print(f"Image : {image_path}")

            if not image_path.is_file():
                print("ATTENTION : image source introuvable.")


if __name__ == "__main__":
    main()
