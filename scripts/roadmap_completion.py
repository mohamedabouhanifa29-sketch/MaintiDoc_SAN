"""Etat de cloture reproductible des 7 phases MaintiDoc SAN.

Ce tableau ne declenche ni tests, ni promotion Qdrant, ni appels Telegram.
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agents.ocr_review import source_entries, read_reviews, approved_transcriptions

REPORT = ROOT / "data/evaluation/roadmap_completion.json"
REQUIRED = {
    "base_vectorielle": ["rag/qdrant_connection.py", "rag/qdrant_version_pin.py",
                          "rag/manage_qdrant_release.py", "rag/backup_qdrant.py"],
    "rag_multimodal": ["rag/fusion_qdrant.py", "rag/fusion_qdrant_rerank.py",
                       "rag/ocr_vision_images.py", "rag/stage_approved_ocr.py",
                       "rag/evaluate_ocr_retrieval.py", "rag/manage_ocr_release.py"],
    "agents": ["agents/workflow.py", "agents/source_validation.py"],
    "mcp_tickets": ["agents/mcp_bridge.py", "agents/ticket_store.py", "mcp_server.py"],
    "gouvernance": ["agents/auth_local.py", "rag/safety_guard.py",
                    "agents/ocr_review.py", "agents/telemetry.py"],
    "evaluation_ml": ["rag/evaluate_reranker.py", "rag/compute_metrics.py",
                      "rag/evaluate_ocr_candidate.py",
                      "data/evaluation/ocr_candidate_metrics.json"],
    "deploiement": ["compose.delivery.yaml", "Dockerfile",
                     "app/streamlit_app.py", "integrations/telegram_bot.py"],
}


def main():
    images = source_entries()
    reviews = {}
    for review in read_reviews():
        reviews[review["element_id"]] = review
    pending = sorted(set(images) - set(reviews))
    approved = [r["element_id"] for r in approved_transcriptions()]
    telegram_ids = [x.strip() for x in os.getenv("TELEGRAM_ALLOWED_CHAT_IDS", "").split(",")
                    if x.strip()]
    telegram_valid = bool(os.getenv("TELEGRAM_BOT_TOKEN", "").strip()) and bool(
        telegram_ids) and all(x.lstrip("-").isdigit() for x in telegram_ids)
    stages = {}
    for name, needed in REQUIRED.items():
        missing = [file for file in needed if not (ROOT / file).is_file()]
        stages[name] = {"code": "PRESENT" if not missing else "INCOMPLETE",
                        "missing_files": missing}
    staging = ROOT / "data/evaluation/ocr_staging_candidate.json"
    benchmark = ROOT / "data/evaluation/ocr_specific_retrieval.json"
    outstanding = []
    if pending:
        outstanding.append({"subject": "ocr_review",
                            "reason": f"{len(pending)} image(s) sans decision de relecture",
                            "ids": pending})
    if not staging.is_file() or not benchmark.is_file():
        outstanding.append({"subject": "ocr_release",
                            "reason": "Candidat OCR et/ou benchmark pas disponibles"})
    else:
        outstanding.append({"subject": "ocr_release",
                            "reason": "Publication controlee non prouvee ; statut a consulter avec rag/manage_ocr_release.py"})
    if not telegram_valid:
        outstanding.append({"subject": "telegram_real",
                            "reason": "Identifiants Telegram reels non configures (optionnel)"})
    result = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "project": "MaintiDoc SAN - SAN-LAB 2000 simulé",
        "code_phases": stages,
        "ocr_total_images": len(images),
        "ocr_approved": approved,
        "ocr_review_pending": pending,
        "telegram_configured": telegram_valid,
        "remaining_external_or_human_actions": outstanding,
        "tests_executed_by_this_script": False,
        "production_aliases_modified": False,
        "status": ("CODE_DELIVERABLE_WITH_APPROVAL_GATES"
                   if all(v["code"] == "PRESENT" for v in stages.values())
                   else "CODE_INCOMPLETE"),
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(result, ensure_ascii=False, indent=2),
                      encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
