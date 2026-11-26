
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from qdrant_connection import connect_qdrant


BASE_DIR = Path(__file__).resolve().parent.parent

ELEMENTS_FILE = (
    BASE_DIR / "data/extracted/elements.json"
)

REPORT_FILE = (
    BASE_DIR / "data/evaluation/corpus_sync_report.json"
)

COLLECTIONS = {
    "maintidoc_text": {"text", "table"},
    "maintidoc_images": {"image"},
}


def load_expected():
    elements = json.loads(
        ELEMENTS_FILE.read_text(encoding="utf-8")
    )

    expected = {
        name: {}
        for name in COLLECTIONS
    }

    for element in elements:
        element_type = element["type"]

        for name, allowed_types in COLLECTIONS.items():
            if element_type not in allowed_types:
                continue

            key = (
                str(element["source"]),
                str(element["id"]),
            )

            if key in expected[name]:
                raise ValueError(
                    f"Element en double : {key}"
                )

            expected[name][key] = element

    return expected


def get_points(client, collection):
    results = []
    offset = None

    while True:
        batch, offset = client.scroll(
            collection_name=collection,
            limit=256,
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )

        results.extend(batch)

        if offset is None:
            break

    return results


def audit_collection(client, name, expected):
    points = get_points(client, name)

    indexed = {}
    counts = Counter()
    inconsistencies = []

    for point in points:
        payload = point.payload or {}

        key = (
            str(payload.get("source")),
            str(payload.get("element_id")),
        )

        counts[key] += 1
        indexed.setdefault(key, []).append(payload)

    expected_keys = set(expected)
    indexed_keys = set(indexed)

    missing = expected_keys - indexed_keys
    obsolete = indexed_keys - expected_keys

    # Plusieurs passages peuvent correspondre
    # a un meme element textuel : ce n'est pas
    # automatiquement un doublon.
    for key in expected_keys & indexed_keys:
        element = expected[key]

        for payload in indexed[key]:
            if str(payload.get("page")) != str(
                element["page"]
            ):
                inconsistencies.append({
                    "source": key[0],
                    "element_id": key[1],
                    "problem": "page_mismatch",
                })

            expected_type = element["type"]
            actual_type = payload.get("type")

            if (
                actual_type is not None
                and actual_type != expected_type
            ):
                inconsistencies.append({
                    "source": key[0],
                    "element_id": key[1],
                    "problem": "type_mismatch",
                })

            if name == "maintidoc_images":
                if payload.get("path") != element.get(
                    "path"
                ):
                    inconsistencies.append({
                        "source": key[0],
                        "element_id": key[1],
                        "problem": "image_path_mismatch",
                    })

    def serialize_keys(keys):
        return [
            {
                "source": source,
                "element_id": element_id,
            }
            for source, element_id in sorted(keys)
        ]

    return {
        "collection": name,
        "expected_elements": len(expected),
        "indexed_elements": len(indexed),
        "indexed_points": len(points),
        "missing_elements": serialize_keys(missing),
        "obsolete_elements": serialize_keys(obsolete),
        "inconsistencies": inconsistencies,
        "multi_chunk_elements": [
            {
                "source": source,
                "element_id": element_id,
                "point_count": count,
            }
            for (source, element_id), count
            in sorted(counts.items())
            if count > 1
        ],
    }


def main():
    print("=" * 55)
    print("MAINTIDOC SAN - CORPUS / QDRANT SYNC")
    print("=" * 55)

    expected = load_expected()
    client = connect_qdrant()

    results = []

    for name in COLLECTIONS:
        if not client.collection_exists(name):
            raise RuntimeError(
                f"Collection absente : {name}"
            )

        result = audit_collection(
            client,
            name,
            expected[name],
        )

        results.append(result)

        print(f"\nCollection : {name}")
        print(
            "Elements attendus :",
            result["expected_elements"]
        )
        print(
            "Elements indexes :",
            result["indexed_elements"]
        )
        print(
            "Points Qdrant :",
            result["indexed_points"]
        )
        print(
            "Elements manquants :",
            len(result["missing_elements"])
        )
        print(
            "Elements obsoletes :",
            len(result["obsolete_elements"])
        )
        print(
            "Incoherences :",
            len(result["inconsistencies"])
        )

    passed = all(
        not item["missing_elements"]
        and not item["obsolete_elements"]
        and not item["inconsistencies"]
        for item in results
    )

    report = {
        "timestamp_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "status": "PASS" if passed else "FAIL",
        "read_only": True,
        "collections": results,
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

    print("\nRESULTAT GLOBAL :", report["status"])
    print("Rapport :", REPORT_FILE)

    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
