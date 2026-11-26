"""Revue humaine des transcriptions des images du PDF; aucune indexation automatique."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from filelock import FileLock

ROOT = Path(__file__).resolve().parent.parent
EXTRACTION = ROOT / "data/extracted/elements.json"
OCR = ROOT / "data/evaluation/ocr_vision_unreviewed.json"
REVIEWS = ROOT / "data/evaluation/ocr_review_decisions.json"
IMAGES = (ROOT / "data/extracted/images").resolve()


def source_entries():
    source = json.loads(EXTRACTION.read_text(encoding="utf-8"))
    by_id = {}
    for entry in source:
        if entry.get("type") != "image":
            continue
        raw_path = entry.get("path")
        if not isinstance(raw_path, str) or not raw_path.strip():
            raise ValueError("Chemin image invalide")
        relative = Path(raw_path.replace("\\", "/"))
        if (relative.is_absolute() or ".." in relative.parts
                or not relative.parts or ":" in relative.parts[0]):
            raise ValueError("Chemin image non autorise")
        image = (ROOT / relative).resolve()
        if not image.is_relative_to(IMAGES) or not image.is_file():
            raise ValueError("Image de corpus absente ou hors du repertoire autorise")
        by_id[entry["id"]] = {"source": entry, "path": image}
    return by_id


def ocr_entries():
    if not OCR.exists():
        return {}
    report = json.loads(OCR.read_text(encoding="utf-8"))
    return {item["element_id"]: item
            for item in report.get("elements", [])
            if isinstance(item, dict) and isinstance(item.get("element_id"), str)}


def read_reviews():
    if not REVIEWS.exists():
        return []
    data = json.loads(REVIEWS.read_text(encoding="utf-8"))
    return data if isinstance(data, list) else []


def submit_review(element_id, decision, transcription, reviewer, role):
    if role != "supervisor":
        raise PermissionError("Revue reservee au superviseur")
    if decision not in {"approved", "rejected", "unreadable"}:
        raise ValueError("Decision inconnue")
    if not reviewer or not reviewer.strip():
        raise ValueError("Identite de relecteur requise")
    source = source_entries()
    if element_id not in source:
        raise ValueError("Element image inexistant")
    if decision == "approved" and (
        not isinstance(transcription, str)
        or not transcription.strip()
        or transcription.strip().upper() == "ILLISIBLE"
    ):
        raise ValueError("Impossible d'approuver une transcription vide ou illisible")
    image_hash = hashlib.sha256(source[element_id]["path"].read_bytes()).hexdigest()
    event = {
        "element_id": element_id,
        "decision": decision,
        "transcription": transcription.strip() if isinstance(transcription, str) else "",
        "reviewer": reviewer,
        "image_sha256": image_hash,
        "reviewed_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    REVIEWS.parent.mkdir(parents=True, exist_ok=True)
    with FileLock(str(REVIEWS) + ".lock", timeout=5):
        existing = read_reviews()
        existing.append(event)
        temporary = REVIEWS.with_suffix(".tmp")
        temporary.write_text(json.dumps(existing, ensure_ascii=False, indent=2),
                             encoding="utf-8")
        temporary.replace(REVIEWS)
    return event


def approved_transcriptions():
    images = source_entries()
    latest = {}
    for row in read_reviews():
        latest[row["element_id"]] = row
    approved = []
    for element_id, row in latest.items():
        if row["decision"] != "approved" or element_id not in images:
            continue
        digest = hashlib.sha256(images[element_id]["path"].read_bytes()).hexdigest()
        if digest == row["image_sha256"]:
            approved.append(row)
    return approved
