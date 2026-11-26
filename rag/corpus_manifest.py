
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent

ELEMENTS_FILE = BASE_DIR / "data/extracted/elements.json"
DOCUMENTS_DIR = BASE_DIR / "data/documents"

MANIFEST_FILE = (
    BASE_DIR / "data/indexes/corpus_manifest.json"
)

REPORT_FILE = (
    BASE_DIR / "data/evaluation/corpus_changes.json"
)


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    digest = hashlib.sha256()

    with path.open("rb") as stream:
        for chunk in iter(
            lambda: stream.read(1024 * 1024), b""
        ):
            digest.update(chunk)

    return digest.hexdigest()


def canonical_content(element):
    if element["type"] == "image":
        raw_path = element.get("path")

        if not isinstance(raw_path, str):
            raise ValueError("Chemin image invalide")

        path = (BASE_DIR / raw_path).resolve()
        allowed = (
            BASE_DIR / "data/extracted/images"
        ).resolve()

        if (
            not path.is_relative_to(allowed)
            or not path.is_file()
        ):
            raise ValueError(
                f"Image absente ou interdite : {raw_path}"
            )

        return sha256_file(path)

    content = json.dumps(
        element.get("content"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )

    return sha256_bytes(content.encode("utf-8"))


def build_manifest():
    elements = json.loads(
        ELEMENTS_FILE.read_text(encoding="utf-8")
    )

    if not isinstance(elements, list):
        raise ValueError("elements.json doit etre une liste")

    records = {}
    sources = {}

    for element in elements:
        if not isinstance(element, dict):
            raise ValueError("Element invalide")

        for field in ("id", "type", "page", "source"):
            if not element.get(field):
                raise ValueError(
                    f"Metadonnee manquante : {field}"
                )

        source = str(element["source"])

        if (
            Path(source).name != source
            or source in (".", "..")
        ):
            raise ValueError("Nom de source invalide")

        pdf_path = DOCUMENTS_DIR / source

        if not pdf_path.is_file():
            raise FileNotFoundError(
                f"PDF source introuvable : {pdf_path}"
            )

        if source not in sources:
            sources[source] = {
                "sha256": sha256_file(pdf_path),
                "size_bytes": pdf_path.stat().st_size,
            }

        key = (
            f"{source}::"
            f"{element['type']}::"
            f"{element['id']}"
        )

        if key in records:
            raise ValueError(
                f"Identifiant en double : {key}"
            )

        records[key] = {
            "element_id": element["id"],
            "type": element["type"],
            "page": element["page"],
            "source": source,
            "content_sha256": canonical_content(element),
        }

    return {
        "schema_version": 1,
        "sources": sources,
        "elements": records,
    }


def compare_manifests(previous, current):
    old = previous.get("elements", {})
    new = current["elements"]

    old_keys = set(old)
    new_keys = set(new)

    added = sorted(new_keys - old_keys)
    removed = sorted(old_keys - new_keys)

    modified = sorted(
        key
        for key in old_keys & new_keys
        if old[key] != new[key]
    )

    unchanged = len(old_keys & new_keys) - len(modified)

    previous_sources = previous.get("sources", {})
    current_sources = current["sources"]

    changed_pdfs = sorted(
        name
        for name in current_sources
        if (
            name in previous_sources
            and current_sources[name]["sha256"]
            != previous_sources[name]["sha256"]
        )
    )

    return {
        "added": added,
        "modified": modified,
        "removed": removed,
        "unchanged_count": unchanged,
        "changed_pdfs": changed_pdfs,
    }


def write_json_atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)

    temporary = path.with_name(path.name + ".tmp")

    temporary.write_text(
        json.dumps(
            data,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--write",
        action="store_true",
        help="Enregistrer le manifeste de reference",
    )

    args = parser.parse_args()

    current = build_manifest()

    if MANIFEST_FILE.exists():
        previous = json.loads(
            MANIFEST_FILE.read_text(encoding="utf-8")
        )
        baseline_exists = True
    else:
        previous = {"elements": {}, "sources": {}}
        baseline_exists = False

    changes = compare_manifests(previous, current)

    report = {
        "timestamp_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "baseline_exists": baseline_exists,
        "dry_run": not args.write,
        "elements_count": len(current["elements"]),
        "sources_count": len(current["sources"]),
        "changes": changes,
    }

    write_json_atomic(REPORT_FILE, report)

    print("=== MAINTIDOC - CORPUS MANIFEST ===")
    print("PDF :", report["sources_count"])
    print("Elements :", report["elements_count"])
    print("Ajouts :", len(changes["added"]))
    print("Modifications :", len(changes["modified"]))
    print("Suppressions :", len(changes["removed"]))
    print("PDF modifies :", changes["changed_pdfs"])
    print("Rapport :", REPORT_FILE)

    if not baseline_exists:
        print(
            "Aucun manifeste precedent : "
            "premiere reference a creer."
        )

    if args.write:
        if baseline_exists and (
            changes["added"]
            or changes["modified"]
            or changes["removed"]
            or changes["changed_pdfs"]
        ):
            raise SystemExit(
                "Changements detectes : enregistrement "
                "refuse pour eviter de perdre la reference. "
                "Examiner le rapport avant toute mise a jour."
            )

        write_json_atomic(MANIFEST_FILE, current)
        print("Manifeste enregistre :", MANIFEST_FILE)
    else:
        print("Mode apercu : manifeste non modifie.")


if __name__ == "__main__":
    main()
