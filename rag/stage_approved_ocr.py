"""Prepare a new isolated Qdrant release including human-approved OCR.

Default mode is read-only. --apply creates candidate collections only, never
switches production aliases. Existing collections are never overwritten.
"""
import argparse
import hashlib
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from qdrant_client import models

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "rag"))
from agents.ocr_review import approved_transcriptions, source_entries
from qdrant_connection import connect_qdrant
from qdrant_version_pin import pin_collections

REPORT = ROOT / "data/evaluation/ocr_staging_candidate.json"


def prepare_entries():
    """Return only reviewed OCR from unmodified, hash-verified source images."""
    images = source_entries()
    items = []
    for review in approved_transcriptions():
        source = images[review["element_id"]]["source"]
        text = review["transcription"].strip()
        if not text or text.upper() == "ILLISIBLE":
            continue
        items.append({
            "element_id": source["id"] + "-OCR",
            "image_element_id": source["id"],
            "content": text,
            "page": source["page"],
            "source": source["source"],
            "type": "ocr_verified",
            "reviewed_by": review["reviewer"],
            "image_sha256": review["image_sha256"],
            "reviewed_at_utc": review["reviewed_at_utc"],
            "embedding_model": "BAAI/bge-m3",
        })
    return sorted(items, key=lambda item: item["element_id"])


def source_digest(entries, source):
    raw = json.dumps({"ocr": entries, "source": source},
                     ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:12]


def get_points(client, name):
    result, offset = [], None
    while True:
        batch, offset = client.scroll(
            collection_name=name, offset=offset, limit=64,
            with_payload=True, with_vectors=True)
        result.extend(batch)
        if offset is None:
            return result


def build_candidate(client, source, entries, names):
    if any(client.collection_exists(name) for name in names.values()):
        raise RuntimeError("Candidate already exists; not overwriting collections.")
    created = []
    try:
        for category, dimension in (("text", 1024), ("images", 512)):
            target = names[category]
            client.create_collection(
                collection_name=target,
                vectors_config=models.VectorParams(
                    size=dimension, distance=models.Distance.COSINE))
            created.append(target)
            copied = get_points(client, source[category])
            for i in range(0, len(copied), 32):
                client.upsert(collection_name=target, wait=True, points=[
                    models.PointStruct(id=point.id, vector=point.vector,
                                       payload=point.payload)
                    for point in copied[i:i + 32]
                ])
        if entries:
            from llama_index.embeddings.huggingface import HuggingFaceEmbedding
            embedder = HuggingFaceEmbedding(model_name="BAAI/bge-m3", device="cpu")
            ocr_points = []
            for entry in entries:
                vec = embedder.get_text_embedding(entry["content"])
                if len(vec) != 1024:
                    raise ValueError("Invalid BGE-M3 dimension")
                point_id = str(uuid.uuid5(uuid.NAMESPACE_URL,
                    "maintidoc:approved_ocr:" + entry["element_id"]))
                ocr_points.append(models.PointStruct(
                    id=point_id, vector=vec, payload=entry))
            client.upsert(collection_name=names["text"], points=ocr_points, wait=True)
        expected = {
            "text": client.count(source["text"], exact=True).count + len(entries),
            "images": client.count(source["images"], exact=True).count,
        }
        for kind, count in expected.items():
            actual = client.count(names[kind], exact=True).count
            if actual != count:
                raise AssertionError(f"{kind}: expected {count}, got {actual}")
        # This preparation must never change active aliases.
        if pin_collections(client) != source:
            raise RuntimeError("Active aliases changed unexpectedly.")
        return expected
    except Exception:
        # Leave candidates for forensic review rather than deleting any data.
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true",
                        help="Create isolated candidate; production stays unchanged")
    args = parser.parse_args()
    entries = prepare_entries()
    client = connect_qdrant()
    source = pin_collections(client)
    suffix = source_digest(entries, source)
    names = {
        "text": f"maintidoc_stage_text_{suffix}",
        "images": f"maintidoc_stage_images_{suffix}",
    }
    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "mode": "CANDIDATE_CREATED" if args.apply else "DRY_RUN",
        "approved_ocr_count": len(entries),
        "approved_ocr_ids": [e["element_id"] for e in entries],
        "source": source, "candidate": names,
        "production_aliases_unchanged": True,
        "human_promotion_required": True,
    }
    if not entries:
        raise RuntimeError("No verified OCR to stage.")
    if args.apply:
        report["points"] = build_candidate(client, source, entries, names)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False),
                      encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
