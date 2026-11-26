
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import torch
import open_clip
from PIL import Image

from llama_index.core import Document
from llama_index.core.node_parser import SentenceSplitter
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from qdrant_client import models

from qdrant_connection import connect_qdrant
from verify_pdf_extraction import (
    read_existing,
    extract_current_pdf,
    compare_elements,
    sha256_file,
    PDF_FILE,
)


BASE_DIR = Path(__file__).resolve().parent.parent
ELEMENTS_FILE = BASE_DIR / "data/extracted/elements.json"

REPORT_FILE = (
    BASE_DIR / "data/evaluation/staging_indexes.json"
)

TEXT_DIM = 1024
IMAGE_DIM = 512

IMAGE_ROOT = (
    BASE_DIR / "data/extracted/images"
).resolve()


def verify_source():
    before = sha256_file(PDF_FILE)

    existing = read_existing()
    current = extract_current_pdf()
    changes = compare_elements(existing, current)

    after = sha256_file(PDF_FILE)

    if before != after or any(changes.values()):
        raise RuntimeError(
            "Le PDF ou son extraction a change. "
            "Construction des index annulee."
        )

    elements = json.loads(
        ELEMENTS_FILE.read_text(encoding="utf-8")
    )

    if not isinstance(elements, list):
        raise ValueError("Format elements.json incorrect.")

    return elements, after


def create_staging(client, name, dimension):
    if client.collection_exists(name):
        raise RuntimeError(
            f"Collection temporaire deja existante : {name}"
        )

    client.create_collection(
        collection_name=name,
        vectors_config=models.VectorParams(
            size=dimension,
            distance=models.Distance.COSINE,
        ),
    )


def make_text_points(elements):
    print("Chargement BGE-M3...", flush=True)

    embedder = HuggingFaceEmbedding(
        model_name="BAAI/bge-m3",
        device="cpu",
    )

    splitter = SentenceSplitter(
        chunk_size=512,
        chunk_overlap=64,
    )

    documents = []

    for element in elements:
        if element["type"] not in ("text", "table"):
            continue

        content = element["content"]

        if isinstance(content, list):
            content = "\n".join(
                " | ".join(str(cell or "") for cell in row)
                for row in content
            )

        if not isinstance(content, str) or not content.strip():
            raise ValueError(
                f"Contenu textuel vide : {element['id']}"
            )

        documents.append(
            Document(
                text=content,
                id_=f"{element['source']}::{element['id']}",
                metadata={
                    "element_id": element["id"],
                    "page": element["page"],
                    "source": element["source"],
                    "type": element["type"],
                },
            )
        )

    nodes = splitter.get_nodes_from_documents(documents)

    points = []
    chunks_per_element = {}

    for node in nodes:
        metadata = node.metadata
        content = node.get_content(metadata_mode="none")

        key = (
            metadata["source"],
            metadata["element_id"],
        )

        chunk_index = chunks_per_element.get(key, 0)
        chunks_per_element[key] = chunk_index + 1

        vector = np.asarray(
            embedder.get_text_embedding(content),
            dtype=np.float32,
        )

        if (
            vector.shape != (TEXT_DIM,)
            or not np.isfinite(vector).all()
            or np.linalg.norm(vector) == 0
        ):
            raise ValueError("Embedding BGE-M3 invalide.")

        point_id = str(uuid.uuid5(
            uuid.NAMESPACE_URL,
            f"maintidoc:text:{key[0]}:{key[1]}:{chunk_index}",
        ))

        points.append(models.PointStruct(
            id=point_id,
            vector=vector.tolist(),
            payload={
                **metadata,
                "content": content,
                "chunk_index": chunk_index,
                "embedding_model": "BAAI/bge-m3",
            },
        ))

    if not points:
        raise ValueError("Aucun passage textuel.")

    return points


def make_image_points(elements):
    images = [
        element
        for element in elements
        if element["type"] == "image"
    ]

    if not images:
        raise ValueError("Aucune image disponible.")

    # CPU pour eviter de saturer la VRAM deja
    # utilisee par Ollama sur le PC.
    device = "cpu"

    print("Chargement CLIP...", flush=True)

    model, _, preprocess = (
        open_clip.create_model_and_transforms(
            "ViT-B-32",
            pretrained="openai",
            device=device,
        )
    )

    model.eval()
    points = []

    for element in images:
        image_path = (
            BASE_DIR / element["path"]
        ).resolve()

        if (
            not image_path.is_relative_to(IMAGE_ROOT)
            or not image_path.is_file()
        ):
            raise ValueError(
                f"Image absente ou interdite : {element['id']}"
            )

        with Image.open(image_path) as image:
            tensor = preprocess(
                image.convert("RGB")
            ).unsqueeze(0).to(device)

        with torch.inference_mode():
            embedding = model.encode_image(tensor)
            embedding = embedding / embedding.norm(
                dim=-1,
                keepdim=True,
            )

        vector = embedding.cpu().numpy()[0]

        if (
            vector.shape != (IMAGE_DIM,)
            or not np.isfinite(vector).all()
        ):
            raise ValueError("Embedding CLIP invalide.")

        point_id = str(uuid.uuid5(
            uuid.NAMESPACE_URL,
            f"maintidoc:image:{element['source']}:{element['id']}",
        ))

        points.append(models.PointStruct(
            id=point_id,
            vector=vector.astype("float32").tolist(),
            payload={
                "element_id": element["id"],
                "page": element["page"],
                "source": element["source"],
                "path": element["path"],
                "type": "image",
                "embedding_model": "ViT-B-32/openai",
            },
        ))

    return points


def validate_staging(client, collection, expected_points):
    count = client.count(
        collection_name=collection,
        exact=True,
    ).count

    if count != len(expected_points):
        raise AssertionError(
            f"Nombre de points incorrect : {collection}"
        )

    found_ids = set()
    offset = None

    while True:
        batch, offset = client.scroll(
            collection_name=collection,
            limit=100,
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )

        found_ids.update(str(item.id) for item in batch)

        if offset is None:
            break

    expected_ids = {
        str(point.id) for point in expected_points
    }

    if found_ids != expected_ids:
        raise AssertionError(
            f"Identifiants differents : {collection}"
        )

    return count


def main():
    print("Verification de la provenance PDF...")
    elements, pdf_sha256 = verify_source()

    print("Construction des embeddings texte...")
    text_points = make_text_points(elements)

    print("Construction des embeddings image...")
    image_points = make_image_points(elements)

    client = connect_qdrant()

    suffix = uuid.uuid4().hex[:12]

    names = {
        "text": f"maintidoc_stage_text_{suffix}",
        "images": f"maintidoc_stage_images_{suffix}",
    }

    created = []

    try:
        for key, points, dimension in (
            ("text", text_points, TEXT_DIM),
            ("images", image_points, IMAGE_DIM),
        ):
            name = names[key]

            create_staging(client, name, dimension)
            created.append(name)

            for start in range(0, len(points), 32):
                client.upsert(
                    collection_name=name,
                    points=points[start:start + 32],
                    wait=True,
                )

            count = validate_staging(
                client, name, points
            )

            print(
                f"{name} : {count} points verifies"
            )

        # Le PDF ne doit pas avoir change
        # pendant la construction des embeddings.
        if sha256_file(PDF_FILE) != pdf_sha256:
            raise RuntimeError(
                "PDF modifie pendant l'indexation."
            )

    except Exception:
        for name in created:
            try:
                client.delete_collection(name)
            except Exception as error:
                print(
                    "Nettoyage manuel necessaire :",
                    name, error,
                )
        raise

    report = {
        "timestamp_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "status": "STAGING_READY",
        "pdf_sha256": pdf_sha256,
        "collections": names,
        "points": {
            "text": len(text_points),
            "images": len(image_points),
        },
        "production_modified": False,
    }

    REPORT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    REPORT_FILE.write_text(
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print("\n=== INDEX DE PREPARATION CONSTRUITS ===")
    print("Texte :", len(text_points))
    print("Images :", len(image_points))
    print("Rapport :", REPORT_FILE)
    print("Collections de production non modifiees.")


if __name__ == "__main__":
    main()
