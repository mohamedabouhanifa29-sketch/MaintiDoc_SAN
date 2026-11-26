"""Recherche OCR contextuelle: ne modifie pas la recherche textuelle standard.

Active uniquement pour une reference explicite FIG-01..FIG-05 dans
la question. Consulte l'index candidat avec provenance OCR humaine.
"""
import json
import re
import sys
from pathlib import Path

# Execution directe de rag/fusion_qdrant.py : Python ne charge pas
# automatiquement la racine du projet dans sys.path.
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from qdrant_client import models
from qdrant_version_pin import pin_collections

ROOT = Path(__file__).resolve().parent.parent
STAGING_REPORT = ROOT / "data/evaluation/ocr_staging_candidate.json"
FIGURE_TO_OCR_ID = {
    "01": "P002-IMAGE-1-OCR",
    "02": "P003-IMAGE-1-OCR",
    "03": "P004-IMAGE-1-OCR",
    "04": "P005-IMAGE-1-OCR",
    "05": "P006-IMAGE-1-OCR",
}
FIGURE_PATTERN = re.compile(r"\bFIG\s*[- ]?\s*0([1-5])\b", flags=re.IGNORECASE)


def figure_ocr_ids(question):
    """No fuzzy OCR routing: AL-01 or generic SAN never opt in."""
    if not isinstance(question, str):
        return []
    found = {match.group(1) for match in FIGURE_PATTERN.finditer(question)}
    return [FIGURE_TO_OCR_ID[f"0{number}"] for number in sorted(found)]


def eligible_candidate(client):
    if not STAGING_REPORT.is_file():
        return None
    report = json.loads(STAGING_REPORT.read_text(encoding="utf-8"))
    if report.get("mode") != "CANDIDATE_CREATED":
        return None
    source = report.get("source")
    target = report.get("candidate", {}).get("text")
    if not isinstance(source, dict) or not isinstance(target, str):
        return None
    if pin_collections(client) != source or not client.collection_exists(target):
        return None
    # Stale review/staging must never leak to a user answer.
    from agents.ocr_review import approved_transcriptions
    from stage_approved_ocr import prepare_entries, source_digest
    approved = prepare_entries()
    if len(approved) != len(approved_transcriptions()):
        return None
    if source_digest(approved, source) != target.removeprefix("maintidoc_stage_text_"):
        return None
    return target


def get_targeted_ocr(client, question):
    ids = figure_ocr_ids(question)
    if not ids:
        return []
    collection = eligible_candidate(client)
    if collection is None:
        return []
    from stage_approved_ocr import prepare_entries
    approved = {entry["element_id"]: entry for entry in prepare_entries()}
    output = []
    for target in ids:
        expected = approved.get(target)
        if expected is None:
            continue
        response, _ = client.scroll(
            collection_name=collection,
            scroll_filter=models.Filter(must=[
                models.FieldCondition(key="element_id",
                                      match=models.MatchValue(value=target)),
                models.FieldCondition(key="type",
                                      match=models.MatchValue(value="ocr_verified")),
            ]),
            limit=2, with_payload=True, with_vectors=False)
        if len(response) != 1 or response[0].payload != expected:
            continue
        item = dict(expected)
        item["score"] = 1.0
        item["retrieval_strategy"] = "verified_ocr_explicit_figure"
        output.append(item)
    return output
