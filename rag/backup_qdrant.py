
import gzip
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from qdrant_connection import connect_qdrant


BASE_DIR = Path(__file__).resolve().parent.parent
BACKUP_DIR = BASE_DIR / "backups" / "qdrant"

COLLECTIONS = {
    "maintidoc_text": 1024,
    "maintidoc_images": 512,
}


def sha256_file(path):
    digest = hashlib.sha256()

    with path.open("rb") as stream:
        for block in iter(
            lambda: stream.read(1024 * 1024), b""
        ):
            digest.update(block)

    return digest.hexdigest()


def export_collection(client, name, expected_dim):
    info = client.get_collection(name)
    config = info.config.params.vectors

    if isinstance(config, dict):
        raise RuntimeError(
            f"Vecteurs nommes non pris en charge : {name}"
        )

    if config.size != expected_dim:
        raise RuntimeError(
            f"Dimension inattendue : {name}"
        )

    records = []
    offset = None

    while True:
        batch, offset = client.scroll(
            collection_name=name,
            limit=64,
            offset=offset,
            with_payload=True,
            with_vectors=True,
        )

        for point in batch:
            vector = point.vector

            if vector is None or isinstance(vector, dict):
                raise RuntimeError(
                    f"Vecteur absent ou incompatible : {point.id}"
                )

            values = (
                vector.tolist()
                if hasattr(vector, "tolist")
                else list(vector)
            )

            if len(values) != expected_dim:
                raise RuntimeError(
                    f"Dimension incorrecte : {point.id}"
                )

            records.append({
                "id": str(point.id),
                "vector": values,
                "payload": point.payload or {},
            })

        if offset is None:
            break

    if not records:
        raise RuntimeError(
            f"Collection vide : {name}"
        )

    records.sort(key=lambda item: item["id"])

    return {
        "collection": name,
        "dimension": expected_dim,
        "distance": "Cosine",
        "points": records,
    }


def main():
    client = connect_qdrant()

    timestamp = datetime.now(timezone.utc).strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    backup_path = BACKUP_DIR / timestamp
    backup_path.mkdir(parents=True, exist_ok=False)

    summary = {
        "created_at_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "format_version": 1,
        "collections": {},
    }

    for name, dimension in COLLECTIONS.items():
        if not client.collection_exists(name):
            raise RuntimeError(
                f"Collection absente : {name}"
            )

        data = export_collection(
            client, name, dimension
        )

        filename = f"{name}.json.gz"
        target = backup_path / filename
        temporary = backup_path / (filename + ".tmp")

        with gzip.open(
            temporary,
            "wt",
            encoding="utf-8",
        ) as stream:
            json.dump(
                data,
                stream,
                ensure_ascii=False,
            )

        temporary.replace(target)

        summary["collections"][name] = {
            "file": filename,
            "points": len(data["points"]),
            "dimension": dimension,
            "sha256": sha256_file(target),
        }

        print(
            f"{name} : "
            f"{len(data['points'])} points sauvegardes"
        )

    summary_file = backup_path / "manifest.json"
    summary_file.write_text(
        json.dumps(
            summary,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    print("\nSAUVEGARDE TERMINEE")
    print("Dossier :", backup_path)
    print("Manifeste :", summary_file)


if __name__ == "__main__":
    main()
