
import json
from datetime import datetime, timezone
from pathlib import Path

from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from qdrant_connection import connect_qdrant


BASE_DIR = Path(__file__).resolve().parent.parent

STAGING_FILE = (
    BASE_DIR / "data/evaluation/staging_indexes.json"
)

VALIDATION_FILE = (
    BASE_DIR / "data/evaluation/staging_validation.json"
)

REPORT_FILE = (
    BASE_DIR / "data/evaluation/staging_search_comparison.json"
)

TEXT_CASES = [
    {
        "question": "Explique-moi ce qu'est une LUN.",
        "expected_id": "P002-TEXT",
    },
    {
        "question": "Que signifie l'alarme AL-03 ?",
        "expected_id": "P005-TABLE-1",
    },
]


def read_points(client, collection, with_vectors=False):
    result = []
    offset = None

    while True:
        batch, offset = client.scroll(
            collection_name=collection,
            limit=64,
            offset=offset,
            with_payload=True,
            with_vectors=with_vectors,
        )

        result.extend(batch)

        if offset is None:
            break

    return result


def search(client, collection, vector, limit=5):
    response = client.query_points(
        collection_name=collection,
        query=vector,
        limit=limit,
        with_payload=True,
    )

    return [
        {
            "element_id": (
                point.payload or {}
            ).get("element_id"),
            "score": round(float(point.score), 6),
        }
        for point in response.points
    ]


def compare_results(old, new):
    old_ids = [item["element_id"] for item in old]
    new_ids = [item["element_id"] for item in new]

    overlap = len(set(old_ids) & set(new_ids))

    return {
        "same_ranking": old_ids == new_ids,
        "overlap": overlap,
        "compared_at": min(len(old_ids), len(new_ids)),
        "production": old,
        "staging": new,
    }


def main():
    staging = json.loads(
        STAGING_FILE.read_text(encoding="utf-8")
    )

    validation = json.loads(
        VALIDATION_FILE.read_text(encoding="utf-8")
    )

    if staging.get("status") != "STAGING_READY":
        raise RuntimeError("Index de preparation non pret.")

    if validation.get("status") != "PASS":
        raise RuntimeError("Validation des index absente.")

    text_stage = staging["collections"]["text"]
    image_stage = staging["collections"]["images"]

    if not text_stage.startswith("maintidoc_stage_text_"):
        raise RuntimeError("Nom staging texte non autorise.")

    if not image_stage.startswith("maintidoc_stage_images_"):
        raise RuntimeError("Nom staging image non autorise.")

    client = connect_qdrant()

    for name in (
        "maintidoc_text",
        "maintidoc_images",
        text_stage,
        image_stage,
    ):
        if not client.collection_exists(name):
            raise RuntimeError(f"Collection absente : {name}")

    print("Chargement BGE-M3...")
    embedder = HuggingFaceEmbedding(
        model_name="BAAI/bge-m3",
        device="cpu",
    )

    text_results = []

    for case in TEXT_CASES:
        question = case["question"]

        print("\nQuestion :", question)

        vector = embedder.get_query_embedding(question)

        old = search(
            client, "maintidoc_text", vector
        )

        new = search(
            client, text_stage, vector
        )

        result = compare_results(old, new)

        expected_id = case["expected_id"]

        result["question"] = question
        result["expected_id"] = expected_id
        result["expected_in_production"] = any(
            item["element_id"] == expected_id
            for item in old
        )
        result["expected_in_staging"] = any(
            item["element_id"] == expected_id
            for item in new
        )

        text_results.append(result)

        print(
            "Top production :",
            [item["element_id"] for item in old],
        )
        print(
            "Top staging :",
            [item["element_id"] for item in new],
        )
        print(
            "Reference attendue dans staging :",
            result["expected_in_staging"],
        )

    # Controle du comportement de recherche image
    # sans recharger CLIP : une image indexee sert
    # de requete a l'identique sur les deux index.
    print("\nComparaison de recherche visuelle...")

    production_images = read_points(
        client,
        "maintidoc_images",
        with_vectors=True,
    )

    image_results = []

    for point in production_images:
        vector = point.vector

        if vector is None or isinstance(vector, dict):
            raise RuntimeError("Vecteur image incompatible.")

        source_id = (point.payload or {}).get("element_id")

        old = search(
            client,
            "maintidoc_images",
            vector,
            limit=3,
        )

        new = search(
            client,
            image_stage,
            vector,
            limit=3,
        )

        result = compare_results(old, new)
        result["query_image_id"] = source_id
        result["source_found_in_staging"] = any(
            item["element_id"] == source_id
            for item in new
        )

        image_results.append(result)

    report = {
        "timestamp_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "production_unchanged": True,
        "text": text_results,
        "images": image_results,
        "summary": {
            "text_cases": len(text_results),
            "text_expected_found": sum(
                item["expected_in_staging"]
                for item in text_results
            ),
            "image_cases": len(image_results),
            "image_source_found": sum(
                item["source_found_in_staging"]
                for item in image_results
            ),
        },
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

    print("\n=== BILAN COMPARAISON ===")
    print(
        "References texte retrouvees :",
        report["summary"]["text_expected_found"],
        "/",
        report["summary"]["text_cases"],
    )
    print(
        "Images retrouvees :",
        report["summary"]["image_source_found"],
        "/",
        report["summary"]["image_cases"],
    )
    print("Rapport :", REPORT_FILE)

    if (
        report["summary"]["text_expected_found"]
        != report["summary"]["text_cases"]
        or report["summary"]["image_source_found"]
        != report["summary"]["image_cases"]
    ):
        raise SystemExit(
            "ATTENTION : comparaison a examiner."
        )


if __name__ == "__main__":
    main()
