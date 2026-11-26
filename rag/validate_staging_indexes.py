
import json
import math
from collections import Counter
from pathlib import Path

from qdrant_connection import connect_qdrant
from verify_pdf_extraction import (
    PDF_FILE,
    sha256_file,
    read_existing,
    extract_current_pdf,
    compare_elements,
)

BASE_DIR = Path(__file__).resolve().parent.parent

STAGING_REPORT = (
    BASE_DIR / "data/evaluation/staging_indexes.json"
)

ELEMENTS_FILE = BASE_DIR / "data/extracted/elements.json"

VALIDATION_REPORT = (
    BASE_DIR / "data/evaluation/staging_validation.json"
)

SPECS = {
    "text": {
        "dimension": 1024,
        "types": {"text", "table"},
        "model": "BAAI/bge-m3",
    },
    "images": {
        "dimension": 512,
        "types": {"image"},
        "model": "ViT-B-32/openai",
    },
}


def read_points(client, collection):
    result = []
    offset = None

    while True:
        batch, offset = client.scroll(
            collection_name=collection,
            limit=64,
            offset=offset,
            with_payload=True,
            with_vectors=True,
        )

        result.extend(batch)

        if offset is None:
            break

    return result


def expected_elements(elements, types):
    result = {}

    for element in elements:
        if element["type"] not in types:
            continue

        key = (
            str(element["source"]),
            str(element["id"]),
        )

        if key in result:
            raise ValueError(
                f"Element duplique : {key}"
            )

        result[key] = element

    return result


def validate_collection(client, name, spec, expected):
    if not client.collection_exists(name):
        raise ValueError(
            f"Collection absente : {name}"
        )

    info = client.get_collection(name)
    config = info.config.params.vectors

    if isinstance(config, dict):
        raise ValueError(
            "Vecteurs nommes non pris en charge"
        )

    if config.size != spec["dimension"]:
        raise ValueError(
            f"Dimension incorrecte : {name}"
        )

    points = read_points(client, name)

    if not points:
        raise ValueError(
            f"Collection vide : {name}"
        )

    observed = Counter()
    point_ids = set()

    for point in points:
        point_id = str(point.id)

        if point_id in point_ids:
            raise ValueError(
                f"Point duplique : {point_id}"
            )

        point_ids.add(point_id)

        payload = point.payload or {}

        key = (
            str(payload.get("source")),
            str(payload.get("element_id")),
        )

        if key not in expected:
            raise ValueError(
                f"Reference inconnue : {key}"
            )

        source_element = expected[key]

        if str(payload.get("page")) != str(
            source_element["page"]
        ):
            raise ValueError(
                f"Page incorrecte : {key}"
            )

        if payload.get("type") != source_element["type"]:
            raise ValueError(
                f"Type incorrect : {key}"
            )

        if payload.get("embedding_model") != spec["model"]:
            raise ValueError(
                f"Modele incorrect : {key}"
            )

        if "content" in payload:
            if not isinstance(payload["content"], str):
                raise ValueError(
                    f"Contenu textuel invalide : {key}"
                )
            if not payload["content"].strip():
                raise ValueError(
                    f"Contenu textuel vide : {key}"
                )

        if source_element["type"] == "image":
            if payload.get("path") != source_element.get(
                "path"
            ):
                raise ValueError(
                    f"Chemin image incorrect : {key}"
                )

        vector = point.vector

        if vector is None or isinstance(vector, dict):
            raise ValueError(
                f"Vecteur incompatible : {key}"
            )

        if len(vector) != spec["dimension"]:
            raise ValueError(
                f"Taille du vecteur incorrecte : {key}"
            )

        if not all(math.isfinite(v) for v in vector):
            raise ValueError(
                f"Vecteur non fini : {key}"
            )

        norm = math.sqrt(
            sum(float(v) * float(v) for v in vector)
        )

        if norm <= 0:
            raise ValueError(
                f"Vecteur nul : {key}"
            )

        observed[key] += 1

    missing = set(expected) - set(observed)

    if missing:
        raise ValueError(
            f"References manquantes : {sorted(missing)}"
        )

    if spec["types"] == {"image"}:
        repeated = [
            key for key, count in observed.items()
            if count != 1
        ]
        if repeated:
            raise ValueError(
                f"Images dupliquees : {repeated}"
            )

    return {
        "collection": name,
        "points": len(points),
        "elements": len(observed),
        "dimension": spec["dimension"],
        "status": "PASS",
    }


def main():
    report = json.loads(
        STAGING_REPORT.read_text(encoding="utf-8")
    )

    if report.get("status") != "STAGING_READY":
        raise ValueError(
            "Index de preparation non valides"
        )

    if sha256_file(PDF_FILE) != report["pdf_sha256"]:
        raise ValueError(
            "Le PDF a change depuis la construction"
        )

    existing = read_existing()
    current = extract_current_pdf()

    if any(compare_elements(existing, current).values()):
        raise ValueError(
            "Extraction PDF non conforme"
        )

    elements = json.loads(
        ELEMENTS_FILE.read_text(encoding="utf-8")
    )

    client = connect_qdrant()
    results = {}

    for category, spec in SPECS.items():
        collection = report["collections"][category]

        # Un index de preparation ne doit jamais
        # utiliser le nom de la production.
        if not collection.startswith(
            f"maintidoc_stage_{category}_"
        ):
            raise ValueError(
                f"Nom de collection interdit : {collection}"
            )

        expected = expected_elements(
            elements,
            spec["types"],
        )

        result = validate_collection(
            client, collection, spec, expected
        )

        if result["points"] != report["points"][category]:
            raise ValueError(
                f"Nombre de points modifie : {collection}"
            )

        results[category] = result

        print(
            f"{category} : "
            f"{result['points']} points, "
            f"{result['elements']} elements — PASS"
        )

    validation = {
        "status": "PASS",
        "production_modified": False,
        "collections": results,
    }

    VALIDATION_REPORT.parent.mkdir(
        parents=True, exist_ok=True
    )

    VALIDATION_REPORT.write_text(
        json.dumps(
            validation,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print("\nVALIDATION DES INDEX : PASS")
    print("Rapport :", VALIDATION_REPORT)


if __name__ == "__main__":
    main()
