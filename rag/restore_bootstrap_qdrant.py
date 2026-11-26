"""Restauration initiale NON DESTRUCTIVE depuis le jeu vectoriel de demonstration."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path

from qdrant_client import models
from qdrant_connection import connect_qdrant

ROOT = Path(__file__).resolve().parent.parent
BACKUP = ROOT / "data" / "bootstrap_qdrant"
SPEC = {"maintidoc_text": 1024, "maintidoc_images": 512}


def load_export():
    manifest = json.loads((BACKUP / "manifest.json").read_text(encoding="utf-8"))
    result = {}
    for name, expected_dim in SPEC.items():
        meta = manifest["collections"][name]
        path = (BACKUP / meta["file"]).resolve()
        if not path.is_relative_to(BACKUP.resolve()):
            raise RuntimeError("Chemin fichier export interdit")
        if hashlib.sha256(path.read_bytes()).hexdigest() != meta["sha256"]:
            raise RuntimeError("SHA-256 incorrect : " + name)
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            data = json.load(stream)
        if (data["collection"] != name or data["dimension"] != expected_dim
                or len(data["points"]) != meta["points"]):
            raise RuntimeError("Manifest incorrect : " + name)
        ids = set()
        for point in data["points"]:
            if point["id"] in ids:
                raise RuntimeError("Doublon : " + name)
            ids.add(point["id"])
            vector = point["vector"]
            if len(vector) != expected_dim or not all(math.isfinite(x) for x in vector):
                raise RuntimeError("Vecteur invalide : " + name)
            payload = point["payload"]
            if not all(payload.get(k) is not None for k in ("element_id", "source", "page", "type")):
                raise RuntimeError("Provenance manquante : " + name)
        result[name] = data
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    exports = load_export()
    client = connect_qdrant()
    counts = {}
    for name, data in exports.items():
        if client.collection_exists(name):
            info = client.get_collection(name)
            cfg = info.config.params.vectors
            if isinstance(cfg, dict) or cfg.size != SPEC[name]:
                raise RuntimeError("Collection incompatible : " + name)
            counts[name] = client.count(name, exact=True).count
        else:
            counts[name] = 0
        if counts[name]:
            print(name, ": deja peuplee, restauration NON necessaire")
        else:
            print(name, ": pret pour", len(data["points"]), "points")

    if not args.apply:
        print("DRY RUN : aucun changement.")
        return

    if any(counts.values()):
        raise RuntimeError("Restauration refusee : une collection contient des vecteurs")

    answer = input("Pour restaurer sur une base vide, saisir RESTAURER 24 : ").strip()
    if answer != "RESTAURER 24":
        raise RuntimeError("Confirmation absente")

    for name, data in exports.items():
        if not client.collection_exists(name):
            client.create_collection(
                name, vectors_config=models.VectorParams(
                    size=SPEC[name], distance=models.Distance.COSINE))
        points = [
            models.PointStruct(id=p["id"], vector=p["vector"], payload=p["payload"])
            for p in data["points"]
        ]
        client.upsert(name, points=points, wait=True)
        n = client.count(name, exact=True).count
        if n != len(points):
            raise RuntimeError("Verification restauration echouee : " + name)
        print("[PASS]", name, n)

    aliases = {x.alias_name: x.collection_name for x in client.get_aliases().aliases}
    expected = {"maintidoc_active_text": "maintidoc_text",
                "maintidoc_active_images": "maintidoc_images"}
    ops = []
    for alias, target in expected.items():
        if alias in aliases and aliases[alias] != target:
            raise RuntimeError("Alias existant inattendu : " + alias)
        if alias not in aliases:
            ops.append(models.CreateAliasOperation(
                create_alias=models.CreateAlias(alias_name=alias, collection_name=target)))
    if ops:
        client.update_collection_aliases(change_aliases_operations=ops)
    print("RESTAURATION PEDAGOGIQUE : PASS")


if __name__ == "__main__":
    main()
