
import json
from pathlib import Path
from collections import defaultdict

import torch
import open_clip

from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from qdrant_connection import connect_qdrant


BASE_DIR = Path(__file__).resolve().parent.parent

OUTPUT_FILE = (
    BASE_DIR / "data" / "retrieval"
    / "evidence_qdrant.json"
)

K = 60
TEXT_WEIGHT = 2.0
IMAGE_WEIGHT = 1.0


def unique_pages(pages):
    return list(dict.fromkeys(pages))


def rrf_fusion(text_pages, image_pages):
    scores = defaultdict(float)

    for rank, page in enumerate(
        unique_pages(text_pages), start=1
    ):
        scores[page] += TEXT_WEIGHT / (K + rank)

    for rank, page in enumerate(
        unique_pages(image_pages), start=1
    ):
        scores[page] += IMAGE_WEIGHT / (K + rank)

    return sorted(
        scores.items(),
        key=lambda item: (-item[1], item[0])
    )


def main():
    print("Connexion a Qdrant...")
    client = connect_qdrant()

    for name in ("maintidoc_text", "maintidoc_images"):
        if not client.collection_exists(name):
            raise RuntimeError(
                f"Collection absente : {name}"
            )

    print("Chargement de BGE-M3...")
    bge = HuggingFaceEmbedding(
        model_name="BAAI/bge-m3",
        device="cpu"
    )

    device = "cuda" if torch.cuda.is_available() else "cpu"

    print(f"Chargement de CLIP sur {device}...")
    clip_model, _, _ = open_clip.create_model_and_transforms(
        "ViT-B-32",
        pretrained="openai",
        device=device
    )

    clip_model.eval()
    tokenizer = open_clip.get_tokenizer("ViT-B-32")

    print("\nMoteur multimodal Qdrant pret.")

    while True:
        question = input("\nQuestion (ou quit) : ").strip()

        if question.lower() in ("quit", "exit", "q"):
            break

        if not question:
            continue

        visual_query = input(
            "Description visuelle en anglais : "
        ).strip() or question

        # Recherche textuelle dans Qdrant
        text_vector = bge.get_query_embedding(question)

        text_result = client.query_points(
            collection_name="maintidoc_text",
            query=text_vector,
            limit=10,
            with_payload=True
        )

        text_points = text_result.points

        text_pages = unique_pages([
            int(point.payload["page"])
            for point in text_points
        ])

        # Recherche visuelle dans Qdrant
        tokens = tokenizer([visual_query]).to(device)

        with torch.no_grad():
            image_vector = clip_model.encode_text(tokens)
            image_vector = image_vector / image_vector.norm(
                dim=-1, keepdim=True
            )

        image_result = client.query_points(
            collection_name="maintidoc_images",
            query=image_vector.cpu().numpy()[0].tolist(),
            limit=10,
            with_payload=True
        )

        image_points = image_result.points

        image_pages = unique_pages([
            int(point.payload["page"])
            for point in image_points
        ])

        # Fusion RRF
        fused = rrf_fusion(text_pages, image_pages)

        evidence = {
            "question": question,
            "visual_query": visual_query,
            "text_evidence": [],
            "image_evidence": [],
            "rrf_pages": []
        }

        # Conserver les 5 meilleures preuves textuelles
        for point in text_points[:5]:
            payload = point.payload or {}

            evidence["text_evidence"].append({
                "element_id": payload.get("element_id"),
                "page": payload.get("page"),
                "source": payload.get("source"),
                "score": float(point.score),
                "content": payload.get("content", "")
            })

        # Conserver les 3 meilleures preuves visuelles
        for point in image_points[:3]:
            payload = point.payload or {}

            evidence["image_evidence"].append({
                "element_id": payload.get("element_id"),
                "page": payload.get("page"),
                "source": payload.get("source"),
                "path": payload.get("path"),
                "score": float(point.score)
            })

        evidence["rrf_pages"] = [
            {
                "page": page,
                "score": float(score)
            }
            for page, score in fused
        ]

        OUTPUT_FILE.parent.mkdir(
            parents=True, exist_ok=True
        )

        OUTPUT_FILE.write_text(
            json.dumps(
                evidence,
                ensure_ascii=False,
                indent=2
            ),
            encoding="utf-8"
        )

        print("\nPAGES TEXTE :", text_pages)
        print("PAGES IMAGE :", image_pages)

        print("\n=== CLASSEMENT RRF QDRANT ===")

        for rank, (page, score) in enumerate(
            fused[:5], start=1
        ):
            sources = []

            if page in text_pages:
                sources.append("BGE-M3")

            if page in image_pages:
                sources.append("CLIP")

            print(
                f"{rank}. Page {page} | "
                f"RRF : {score:.6f} | "
                f"Sources : {', '.join(sources)}"
            )

        print("\nPreuves sauvegardees :", OUTPUT_FILE)


if __name__ == "__main__":
    main()
