
import gzip
import hashlib
import json
import math
import uuid
from datetime import datetime, timezone
from pathlib import Path

from qdrant_client import models
from qdrant_connection import connect_qdrant


BASE_DIR = Path(__file__).resolve().parent.parent
BACKUP_DIR = BASE_DIR / "backups" / "qdrant"
REPORT_FILE = (
    BASE_DIR / "data" / "evaluation"
    / "qdrant_restore_test.json"
)

COLLECTIONS = {
    "maintidoc_text": 1024,
    "maintidoc_images": 512,
}


def file_sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(
            lambda: stream.read(1024 * 1024),
            b"",
        ):
            digest.update(chunk)
    return digest.hexdigest()


def latest_backup():
    candidates = sorted(
        (
            path for path in BACKUP_DIR.iterdir()
            if path.is_dir()
            and (path / "manifest.json").is_file()
        ),
        reverse=True,
    )

    if not candidates:
        raise FileNotFoundError(
            "Aucune sauvegarde Qdrant disponible."
        )

    return candidates[0]


def load_backup(backup_dir, name, dimension):
    manifest = json.loads(
        (backup_dir / "manifest.json").read_text(
            encoding="utf-8"
        )
    )

    info = manifest["collections"][name]
    filename = info["file"]

    if filename != name + ".json.gz":
        raise ValueError("Nom de fichier inattendu.")

    path = backup_dir / filename

    if file_sha256(path) != info["sha256"]:
        raise ValueError(
            f"Empreinte SHA-256 incorrecte : {name}"
        )

    with gzip.open(path, "rt", encoding="utf-8") as f:
        data = json.load(f)

    if data["collection"] != name:
        raise ValueError("Collection incorrecte.")

    if data["dimension"] != dimension:
        raise ValueError("Dimension incorrecte.")

    if info["dimension"] != dimension:
        raise ValueError("Dimension manifeste incorrecte.")

    if data.get("distance", "").lower() != "cosine":
        raise ValueError("Distance non prise en charge.")

    points = data["points"]

    if len(points) != info["points"]:
        raise ValueError("Nombre de points incorrect.")

    ids = set()

    for point in points:
        point_id = point["id"]
        vector = point["vector"]

        if point_id in ids:
            raise ValueError("Identifiant duplique.")

        ids.add(point_id)

        uuid.UUID(point_id)

        if len(vector) != dimension:
            raise ValueError("Vecteur de taille incorrecte.")

        if not all(math.isfinite(v) for v in vector):
            raise ValueError("Vecteur non fini.")

        if not isinstance(point["payload"], dict):
            raise ValueError("Payload invalide.")

    return points


def read_points(client, collection):
    points = []
    offset = None

    while True:
        batch, offset = client.scroll(
            collection_name=collection,
            limit=64,
            offset=offset,
            with_payload=True,
            with_vectors=True,
        )
        points.extend(batch)

        if offset is None:
            break

    return points


def main():
    backup_dir = latest_backup()
    print("Sauvegarde :", backup_dir)

    # Validation integrale AVANT toute creation Qdrant.
    datasets = {
        name: load_backup(
            backup_dir, name, dimension
        )
        for name, dimension in COLLECTIONS.items()
    }

    client = connect_qdrant()
    created = []
    results = []

    try:
        for name, dimension in COLLECTIONS.items():
            temporary_name = (
                "maintidoc_restore_test_"
                + uuid.uuid4().hex[:12]
            )

            print("\nCollection temporaire :", temporary_name)

            client.create_collection(
                collection_name=temporary_name,
                vectors_config=models.VectorParams(
                    size=dimension,
                    distance=models.Distance.COSINE,
                ),
            )

            created.append(temporary_name)

            original_points = datasets[name]

            for start in range(0, len(original_points), 32):
                batch = original_points[start:start + 32]

                client.upsert(
                    collection_name=temporary_name,
                    points=[
                        models.PointStruct(
                            id=point["id"],
                            vector=point["vector"],
                            payload=point["payload"],
                        )
                        for point in batch
                    ],
                    wait=True,
                )

            restored = read_points(
                client, temporary_name
            )

            originals_by_id = {
                str(point["id"]): point
                for point in original_points
            }

            restored_by_id = {
                str(point.id): point
                for point in restored
            }

            if set(originals_by_id) != set(restored_by_id):
                raise AssertionError(
                    "Identifiants de points differents."
                )

            for point_id, original in originals_by_id.items():
                restored_point = restored_by_id[point_id]

                if restored_point.payload != original["payload"]:
                    raise AssertionError(
                        f"Payload different : {point_id}"
                    )

                restored_vector = restored_point.vector

                if (
                    isinstance(restored_vector, dict)
                    or restored_vector is None
                    or len(restored_vector) != dimension
                ):
                    raise AssertionError(
                        f"Vecteur invalide : {point_id}"
                    )

                # Qdrant peut renormaliser les vecteurs
                # avec la distance COSINE.
                old = original["vector"]
                norm = math.sqrt(sum(v * v for v in old))

                if norm == 0:
                    raise AssertionError("Vecteur nul.")

                maximum_error = max(
                    abs(float(a) / norm - float(b))
                    for a, b in zip(old, restored_vector)
                )

                if maximum_error > 1e-4:
                    raise AssertionError(
                        f"Vecteur different : {point_id}"
                    )

            results.append({
                "source_collection": name,
                "restored_points": len(restored),
                "dimension": dimension,
                "status": "PASS",
            })

            print(
                f"PASS : {len(restored)} points, "
                "identifiants, payloads et vecteurs verifies"
            )

    finally:
        # Ne supprimer QUE les collections creees
        # par ce test dans cette execution.
        for temporary_name in created:
            try:
                client.delete_collection(temporary_name)
                print("Collection de test supprimee :", temporary_name)
            except Exception as exc:
                print(
                    "ATTENTION : nettoyage manuel necessaire :",
                    temporary_name,
                    str(exc),
                )

    report = {
        "timestamp_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "backup": str(backup_dir),
        "status": "PASS",
        "collections": results,
    }

    REPORT_FILE.parent.mkdir(
        parents=True, exist_ok=True
    )

    REPORT_FILE.write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("\nRESTAURATION DE TEST : PASS")
    print("Rapport :", REPORT_FILE)


if __name__ == "__main__":
    main()
