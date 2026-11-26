
import json
from pathlib import Path

import numpy as np
import torch
import open_clip
from PIL import Image

BASE_DIR = Path(__file__).resolve().parent.parent
ELEMENTS_FILE = BASE_DIR / "data" / "extracted" / "elements.json"
INDEX_DIR = BASE_DIR / "data" / "indexes" / "images"

MODEL_NAME = "ViT-B-32"
PRETRAINED = "openai"


def main():
    elements = json.loads(
        ELEMENTS_FILE.read_text(encoding="utf-8")
    )

    images = [e for e in elements if e["type"] == "image"]

    if not images:
        raise ValueError("Aucune image extraite.")

    device = "cuda" if torch.cuda.is_available() else "cpu"

    print(f"Images a indexer : {len(images)}")
    print(f"Peripherique utilise : {device}")

    print("Chargement du modele CLIP...")
    model, _, preprocess = open_clip.create_model_and_transforms(
        MODEL_NAME,
        pretrained=PRETRAINED,
        device=device,
    )

    model.eval()

    vectors = []
    metadata = []

    for element in images:
        image_path = BASE_DIR / element["path"]

        with Image.open(image_path) as img:
            image_tensor = preprocess(
                img.convert("RGB")
            ).unsqueeze(0).to(device)

        with torch.no_grad():
            embedding = model.encode_image(image_tensor)
            embedding = embedding / embedding.norm(
                dim=-1, keepdim=True
            )

        vectors.append(embedding.cpu().numpy()[0])

        metadata.append({
            "element_id": element["id"],
            "page": element["page"],
            "source": element["source"],
            "path": element["path"],
        })

        print(f"Image indexee : {element['id']}")

    INDEX_DIR.mkdir(parents=True, exist_ok=True)

    np.save(
        INDEX_DIR / "vectors.npy",
        np.stack(vectors).astype("float32"),
    )

    (INDEX_DIR / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("\nINDEX VISUEL CREE AVEC SUCCES")
    print(f"Images indexees : {len(metadata)}")
    print(f"Dossier : {INDEX_DIR}")


if __name__ == "__main__":
    main()
