
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from qdrant_connection import connect_qdrant


BASE_DIR = Path(__file__).resolve().parent.parent

REPORT_FILE = (
    BASE_DIR / "data" / "evaluation"
    / "qdrant_integrity_report.json"
)

COLLECTIONS = {
    "maintidoc_text": {
        "dimension": 1024,
        "required": [
            "element_id",
            "page",
            "source",
            "content",
            "embedding_model",
        ],
    },
    "maintidoc_images": {
        "dimension": 512,
        "required": [
            "element_id",
            "page",
            "source",
            "path",
            "embedding_model",
        ],
    },
}


def read_all_points(client, collection):
    points = []
    offset = None

    while True:
        batch, offset = client.scroll(
            collection_name=collection,
            limit=256,
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )

        points.extend(batch)

        if offset is None:
            break

    return points


def audit_collection(client, name, spec):
    result = {
        "collection": name,
        "exists": False,
        "expected_dimension": spec["dimension"],
        "actual_dimension": None,
        "point_count": 0,
        "missing_metadata": [],
        "duplicate_elements": [],
        "issues": [],
    }

    if not client.collection_exists(name):
        result["issues"].append("Collection absente")
        return result

    result["exists"] = True

    info = client.get_collection(name)
    vectors_config = info.config.params.vectors

    if isinstance(vectors_config, dict):
        result["issues"].append(
            "Configuration de vecteurs nommes : "
            "verification manuelle requise"
        )
    else:
        actual_dimension = vectors_config.size
        result["actual_dimension"] = actual_dimension

        if actual_dimension != spec["dimension"]:
            result["issues"].append(
                "Dimension incorrecte : "
                f"{actual_dimension}"
            )

    points = read_all_points(client, name)
    result["point_count"] = len(points)

    keys = []

    for point in points:
        payload = point.payload or {}
        missing = [
            key
            for key in spec["required"]
            if key not in payload
            or payload[key] is None
            or (
                isinstance(payload[key], str)
                and not payload[key].strip()
            )
        ]

        if missing:
            result["missing_metadata"].append({
                "point_id": str(point.id),
                "missing": missing,
            })

        element_id = payload.get("element_id")
        source = payload.get("source")

        if element_id and source:
            keys.append(
                (str(source), str(element_id))
            )

    counts = Counter(keys)

    result["duplicate_elements"] = [
        {
            "source": source,
            "element_id": element_id,
            "count": count,
        }
        for (source, element_id), count
        in counts.items()
        if count > 1
    ]

    if result["missing_metadata"]:
        result["issues"].append(
            "Metadonnees obligatoires manquantes"
        )

    if result["duplicate_elements"]:
        result["issues"].append(
            "Doublons logiques detectes"
        )

    if not points:
        result["issues"].append(
            "Collection vide"
        )

    return result


def main():
    print("=" * 55)
    print("MAINTIDOC SAN - AUDIT QDRANT")
    print("=" * 55)

    client = connect_qdrant()
    results = []

    for name, spec in COLLECTIONS.items():
        result = audit_collection(
            client, name, spec
        )

        results.append(result)

        print(f"\nCollection : {name}")
        print(
            "Points :",
            result["point_count"]
        )
        print(
            "Dimension :",
            result["actual_dimension"]
        )
        print(
            "Metadonnees incompletes :",
            len(result["missing_metadata"])
        )
        print(
            "Doublons logiques :",
            len(result["duplicate_elements"])
        )
        print(
            "Problemes :",
            result["issues"] or "Aucun"
        )

    successful = all(
        result["exists"]
        and not result["issues"]
        for result in results
    )

    report = {
        "timestamp_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "status": "PASS" if successful else "FAIL",
        "collections": results,
    }

    REPORT_FILE.parent.mkdir(
        parents=True, exist_ok=True
    )

    REPORT_FILE.write_text(
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print("\nRESULTAT GLOBAL :", report["status"])
    print("Rapport :", REPORT_FILE)

    if not successful:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
