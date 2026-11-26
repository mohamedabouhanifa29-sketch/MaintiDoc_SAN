
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pymupdf


BASE_DIR = Path(__file__).resolve().parent.parent

PDF_FILE = (
    BASE_DIR / "data/documents"
    / "Manuel_Maintenance_SAN_Projet_Integrateur.pdf"
)

ELEMENTS_FILE = (
    BASE_DIR / "data/extracted/elements.json"
)

REPORT_FILE = (
    BASE_DIR / "data/evaluation"
    / "pdf_extraction_verification.json"
)


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    digest = hashlib.sha256()

    with path.open("rb") as stream:
        for chunk in iter(
            lambda: stream.read(1024 * 1024),
            b"",
        ):
            digest.update(chunk)

    return digest.hexdigest()


def content_hash(content):
    raw = json.dumps(
        content,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")

    return sha256_bytes(raw)


def read_existing():
    elements = json.loads(
        ELEMENTS_FILE.read_text(encoding="utf-8")
    )

    result = {}

    for item in elements:
        key = item["id"]

        if key in result:
            raise ValueError(
                f"Identifiant duplique : {key}"
            )

        if item["type"] == "image":
            image_path = (
                BASE_DIR / item["path"]
            ).resolve()

            allowed = (
                BASE_DIR / "data/extracted/images"
            ).resolve()

            if (
                not image_path.is_relative_to(allowed)
                or not image_path.is_file()
            ):
                raise ValueError(
                    f"Image absente ou interdite : {key}"
                )

            digest = sha256_file(image_path)
        else:
            digest = content_hash(
                item.get("content")
            )

        result[key] = {
            "type": item["type"],
            "page": item["page"],
            "source": item["source"],
            "sha256": digest,
        }

    return result


def extract_current_pdf():
    result = {}

    with pymupdf.open(PDF_FILE) as document:
        for index, page in enumerate(document):
            number = index + 1

            text = page.get_text("text").strip()

            if text:
                key = f"P{number:03d}-TEXT"
                result[key] = {
                    "type": "text",
                    "page": number,
                    "source": PDF_FILE.name,
                    "sha256": content_hash(text),
                }

            tables = page.find_tables().tables

            for table_index, table in enumerate(
                tables, start=1
            ):
                key = (
                    f"P{number:03d}-TABLE-"
                    f"{table_index}"
                )

                result[key] = {
                    "type": "table",
                    "page": number,
                    "source": PDF_FILE.name,
                    "sha256": content_hash(
                        table.extract()
                    ),
                }

            for image_index, image in enumerate(
                page.get_images(full=True), start=1
            ):
                key = (
                    f"P{number:03d}-IMAGE-"
                    f"{image_index}"
                )

                image_data = document.extract_image(
                    image[0]
                )

                result[key] = {
                    "type": "image",
                    "page": number,
                    "source": PDF_FILE.name,
                    "sha256": sha256_bytes(
                        image_data["image"]
                    ),
                }

    return result


def compare_elements(existing, current):
    old_keys = set(existing)
    new_keys = set(current)

    missing = sorted(new_keys - old_keys)
    obsolete = sorted(old_keys - new_keys)

    modified = sorted(
        key
        for key in old_keys & new_keys
        if existing[key] != current[key]
    )

    return {
        "missing": missing,
        "obsolete": obsolete,
        "modified": modified,
    }


def main():
    if not PDF_FILE.is_file():
        raise FileNotFoundError(PDF_FILE)

    if not ELEMENTS_FILE.is_file():
        raise FileNotFoundError(ELEMENTS_FILE)

    pdf_sha_before = sha256_file(PDF_FILE)

    existing = read_existing()
    current = extract_current_pdf()

    pdf_sha_after = sha256_file(PDF_FILE)

    changes = compare_elements(
        existing, current
    )

    passed = (
        pdf_sha_before == pdf_sha_after
        and not any(changes.values())
    )

    report = {
        "timestamp_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "status": "PASS" if passed else "FAIL",
        "pdf": PDF_FILE.name,
        "pdf_sha256": pdf_sha_after,
        "pdf_unchanged_during_check": (
            pdf_sha_before == pdf_sha_after
        ),
        "existing_elements": len(existing),
        "current_elements": len(current),
        "changes": changes,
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

    print("=" * 55)
    print("MAINTIDOC - VERIFICATION EXTRACTION PDF")
    print("=" * 55)

    print("PDF :", PDF_FILE.name)
    print("Elements existants :", len(existing))
    print("Elements du PDF :", len(current))
    print("Manquants :", len(changes["missing"]))
    print("Obsoletes :", len(changes["obsolete"]))
    print("Modifies :", len(changes["modified"]))
    print("Resultat :", report["status"])
    print("Rapport :", REPORT_FILE)

    if not passed:
        raise SystemExit(
            "Extraction non conforme : "
            "reindexation interdite."
        )


if __name__ == "__main__":
    main()
