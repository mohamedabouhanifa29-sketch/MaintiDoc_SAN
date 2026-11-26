
import time

PROCESS_START = time.perf_counter()

import json
from pathlib import Path
from collections import defaultdict

import torch
import open_clip

from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from qdrant_connection import connect_qdrant


IMPORT_SECONDS = time.perf_counter() - PROCESS_START

BASE_DIR = Path(__file__).resolve().parent.parent

OUTPUT_FILE = (
    BASE_DIR / "data" / "retrieval"
    / "evidence_qdrant.json"
)

PROFILE_FILE = (
    BASE_DIR / "data" / "evaluation"
    / "fusion_qdrant_breakdown.json"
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


def measure(label, action, measurements):
    start = time.perf_counter()
    result = action()

    duration = round(
        time.perf_counter() - start, 3
    )

    measurements[label] = duration

    print(f"{label} : {duration:.3f} s", flush=True)

    return result


from qdrant_version_pin import pin_collections


def main():
    measurements = {
        "imports_seconds": round(
            IMPORT_SECONDS, 3
        )
    }

    print("=" * 55)
    print("MAINTIDOC - PROFILAGE FUSION QDRANT")
    print("=" * 55)
    print(
        "Imports Python :",
        measurements["imports_seconds"],
        "s"
    )

    def connect_and_check():
        client = connect_qdrant()

        for name in (
            "maintidoc_active_text",
            "maintidoc_active_images",
        ):
            if not client.collection_exists(name):
                raise RuntimeError(
                    f"Collection absente : {name}"
                )

        return client

    client = measure(
        "qdrant_connection_seconds",
        connect_and_check,
        measurements,
    )

    bge = measure(
        "bge_load_seconds",
        lambda: HuggingFaceEmbedding(
            model_name="BAAI/bge-m3",
            device="cpu",
        ),
        measurements,
    )

    device = (
        "cuda"
        if torch.cuda.is_available()
        else "cpu"
    )

    print("Appareil CLIP :", device)

    clip_model, _, _ = measure(
        "clip_load_seconds",
        lambda: open_clip.create_model_and_transforms(
            "ViT-B-32",
            pretrained="openai",
            device=device,
        ),
        measurements,
    )

    clip_model.eval()

    tokenizer = open_clip.get_tokenizer(
        "ViT-B-32"
    )

    print("\nMoteur multimodal pret.")

    while True:
        question = input(
            "\nQuestion (ou quit) : "
        ).strip()

        if question.lower() in (
            "quit", "exit", "q"
        ):
            break

        if not question:
            continue

        visual_query = input(
            "Description visuelle en anglais : "
        ).strip() or question

        version_pin = pin_collections(client)
        text_collection = version_pin["text"]
        image_collection = version_pin["images"]
        print("Version corpus :", version_pin["version"])
        query_start = time.perf_counter()
        query_times = {}

        text_vector = measure(
            "bge_embedding_seconds",
            lambda: bge.get_query_embedding(
                question
            ),
            query_times,
        )

        text_result = measure(
            "qdrant_text_query_seconds",
            lambda: client.query_points(
                collection_name=text_collection,
                query=text_vector,
                limit=10,
                with_payload=True,
            ),
            query_times,
        )

        text_points = text_result.points

        # OCR relu a part, uniquement si FIG-01..FIG-05 est demande
        # explicitement ; les requetes ordinaires gardent leur Top 10.
        from ocr_sidecar import get_targeted_ocr
        targeted_ocr = get_targeted_ocr(client, question)

        text_pages = unique_pages([
            int(point.payload["page"])
            for point in text_points
        ])

        def encode_visual_query():
            tokens = tokenizer(
                [visual_query]
            ).to(device)

            with torch.no_grad():
                vector = clip_model.encode_text(
                    tokens
                )

                vector = (
                    vector
                    / vector.norm(
                        dim=-1,
                        keepdim=True,
                    )
                )

            return (
                vector.cpu()
                .numpy()[0]
                .tolist()
            )

        image_vector = measure(
            "clip_embedding_seconds",
            encode_visual_query,
            query_times,
        )

        image_result = measure(
            "qdrant_image_query_seconds",
            lambda: client.query_points(
                collection_name=image_collection,
                query=image_vector,
                limit=10,
                with_payload=True,
            ),
            query_times,
        )

        image_points = image_result.points

        image_pages = unique_pages([
            int(point.payload["page"])
            for point in image_points
        ])

        fused = measure(
            "rrf_fusion_seconds",
            lambda: rrf_fusion(
                text_pages,
                image_pages,
            ),
            query_times,
        )

        evidence = {
            "question": question,
            "visual_query": visual_query,
            "text_evidence": [],
            "image_evidence": [],
            "rrf_pages": [],
        }

        for point in text_points[:5]:
            payload = point.payload or {}

            evidence["text_evidence"].append({
                "element_id": payload.get(
                    "element_id"
                ),
                "page": payload.get("page"),
                "source": payload.get("source"),
                "score": float(point.score),
                "content": payload.get(
                    "content", ""
                ),
            })

        # Les cinq preuves habituelles restent intactes, les OCR
        # cibles sont ajoutes seulement a une question FIG explicite.
        evidence["text_evidence"].extend(targeted_ocr)
        evidence["ocr_sidecar"] = {
            "mode": "explicit_figure_only",
            "count": len(targeted_ocr),
            "production_text_unchanged": True,
        }

        for point in image_points[:3]:
            payload = point.payload or {}

            evidence["image_evidence"].append({
                "element_id": payload.get(
                    "element_id"
                ),
                "page": payload.get("page"),
                "source": payload.get("source"),
                "path": payload.get("path"),
                "score": float(point.score),
            })

        evidence["rrf_pages"] = [
            {
                "page": page,
                "score": float(score),
            }
            for page, score in fused
        ]

        OUTPUT_FILE.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        OUTPUT_FILE.write_text(
            json.dumps(
                evidence,
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        query_times["query_total_seconds"] = round(
            time.perf_counter() - query_start,
            3,
        )

        report = {
            "question": question,
            "visual_query": visual_query,
            "device_clip": device,
            "startup": measurements,
            "query": query_times,
            "text_results": len(
                evidence["text_evidence"]
            ),
            "image_results": len(
                evidence["image_evidence"]
            ),
            "text_ids": [
                item["element_id"]
                for item in evidence["text_evidence"]
            ],
            "image_ids": [
                item["element_id"]
                for item in evidence["image_evidence"]
            ],
        }

        PROFILE_FILE.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        PROFILE_FILE.write_text(
            json.dumps(
                report,
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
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

        print("\n=== PERFORMANCE ===")
        print(
            "Requete totale :",
            query_times["query_total_seconds"],
            "s",
        )
        print("Profil :", PROFILE_FILE)
        print("Preuves :", OUTPUT_FILE)


if __name__ == "__main__":
    main()
