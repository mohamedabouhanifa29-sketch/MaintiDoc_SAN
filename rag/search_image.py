
import json
from pathlib import Path

import numpy as np
import torch
import open_clip

BASE_DIR = Path(__file__).resolve().parent.parent
INDEX_DIR = BASE_DIR / "data" / "indexes" / "images"

MODEL_NAME = "ViT-B-32"
PRETRAINED = "openai"


def main():
    vectors_path = INDEX_DIR / "vectors.npy"
    metadata_path = INDEX_DIR / "metadata.json"

    if not vectors_path.exists() or not metadata_path.exists():
        raise FileNotFoundError(
            "Index visuel introuvable. Lance build_image_index.py."
        )

    vectors = np.load(vectors_path)
    metadata = json.loads(
        metadata_path.read_text(encoding="utf-8")
    )

    if len(vectors) != len(metadata):
        raise ValueError("Incoherence entre vecteurs et metadonnees.")

    device = "cuda" if torch.cuda.is_available() else "cpu"

    print(f"Chargement CLIP sur {device}...")

    model, _, _ = open_clip.create_model_and_transforms(
        MODEL_NAME,
        pretrained=PRETRAINED,
        device=device,
    )

    tokenizer = open_clip.get_tokenizer(MODEL_NAME)
    model.eval()

    while True:
        question = input(
            "\nDescription de l'image (ou 'quit') : "
        ).strip()

        if question.lower() in ("quit", "exit", "q"):
            break

        if not question:
            continue

        tokens = tokenizer([question]).to(device)

        with torch.no_grad():
            text_embedding = model.encode_text(tokens)
            text_embedding = text_embedding / text_embedding.norm(
                dim=-1, keepdim=True
            )

        query_vector = text_embedding.cpu().numpy()[0]

        scores = vectors @ query_vector
        top_indices = np.argsort(scores)[::-1][:3]

        print("\n=== IMAGES LES PLUS PERTINENTES ===")

        for rank, index in enumerate(top_indices, start=1):
            item = metadata[int(index)]

            print(f"\nResultat {rank}")
            print(f"Score CLIP : {scores[index]:.4f}")
            print(f"Page : {item['page']}")
            print(f"Element : {item['element_id']}")
            print(f"Image : {BASE_DIR / item['path']}")


if __name__ == "__main__":
    main()
