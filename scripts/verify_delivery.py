"""Valide l'archive de rendu et l'absence de donnees locales privees."""
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent.parent
ZIP = ROOT / "deliverables" / "MaintiDoc_SAN_Rendu_20261123.zip"
REQUIRED = {
    "README.md", "requirements.docker.txt", "mcp_server.py", "Dockerfile", "Dockerfile.mlflow",
    "compose.qdrant.yaml", "compose.delivery.yaml",
    "app/streamlit_app.py", "agents/workflow.py",
    "agents/auth_local.py", "agents/ticket_store.py",
    "rag/finetune_reranker_head.py", "models/reranker_candidate_head.pt",
    "data/evaluation/finetune_experiment.json", "data/evaluation/delivery_smoke.json",
    "data/bootstrap_qdrant/manifest.json",
    "data/bootstrap_qdrant/maintidoc_text.json.gz",
    "data/bootstrap_qdrant/maintidoc_images.json.gz",
    "tests/test_ticket_security.py", "documentation/ETAT_ROADMAP.md",
    "tests/test_telegram_offline.py", "tests/test_ocr_review.py",
    "rag/evaluate_reranker_candidate.py",
    "data/evaluation/finetune_heldout_comparison.json",
    "agents/ocr_review.py", "rag/test_release_manager_isolated.py",
    "scripts/verify_runtime_connections.py",
    "rag/stage_approved_ocr.py", "tests/test_stage_approved_ocr.py",
    "documentation/OCR_INDEXATION_CONTROLEE.md",
    "rag/evaluate_ocr_candidate.py",
    "documentation/BILAN_LIVRAISON_20261125.md",
    "tests/test_ocr_vision_resume.py", "rag/ocr_vision_images.py",
    "rag/evaluate_ocr_retrieval.py", "tests/test_ocr_specific_retrieval.py",
    "rag/manage_ocr_release.py", "scripts/roadmap_completion.py",
    "documentation/OCR_PUBLICATION_ET_ROLLBACK.md",
    "documentation/TELEGRAM_CONFIGURATION.md",
    "rag/ocr_sidecar.py", "tests/test_ocr_sidecar.py",
}
FORBIDDEN = ("data/private/", "data/tickets/", ".venv/", "backups/",
             "data/mlflow/", "data/retrieval/", ".streamlit/secrets.toml",
             "runtime_events.jsonl", "ocr_review_decisions.json", ".env")


def main():
    with ZipFile(ZIP) as zf:
        failed_entry = zf.testzip()
        if failed_entry is not None:
            raise RuntimeError("Archive endommagee: " + failed_entry)
        files = set(zf.namelist())
    missing = REQUIRED - files
    if missing:
        raise RuntimeError("Fichiers requis absents: " + repr(sorted(missing)))
    leaking = [
        f for f in files
        if any(f.startswith(prefix) or prefix in f for prefix in FORBIDDEN)
    ]
    if leaking:
        raise RuntimeError("Fichiers locaux interdits : " + repr(leaking))
    print("[PASS] ZIP valide")
    print("[PASS] Contenu requis :", len(REQUIRED), "fichiers")
    print("[PASS] Secret et base privee exclus")
    print("[PASS] Fichiers archives :", len(files))
    print("[PASS] Taille :", round(ZIP.stat().st_size / 1024 / 1024, 2), "Mo")


if __name__ == "__main__":
    main()
