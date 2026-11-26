"""Prepare un ZIP de rendu propre : aucun secret, venv, historique prive ou log."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent.parent
OUTDIR = ROOT / "deliverables"
OUTPUT = OUTDIR / "MaintiDoc_SAN_Rendu_20261123.zip"
INCLUDE_DIRS = (
    "agents", "app", "rag", "tests", "documentation", "integrations", "scripts", "models",
    "data/documents", "data/extracted", "data/indexes", "data/bootstrap_qdrant", "data/evaluation",
)
INCLUDE_FILES = {
    "README.md", "requirements.txt", "requirements.docker.txt", "requirements.extra.txt",
    "Dockerfile", "Dockerfile.mlflow", ".dockerignore", ".gitignore",
    "compose.qdrant.yaml", "compose.delivery.yaml", "mcp_server.py",
    "test_mcp_client.py",
}
EXCLUDE_NAMES = {
    "__pycache__", ".venv", ".git", "data/private", "data/tickets",
    "data/mlflow", "data/retrieval", "data/evaluation/release_journal",
    "backups", "logs", "deliverables",
}
MAX_FILE = 70 * 1024 * 1024


def allowed(rel):
    text = rel.as_posix()
    if any(text == x or text.startswith(x + "/") for x in EXCLUDE_NAMES):
        return False
    if any(part == "__pycache__" for part in rel.parts):
        return False
    if rel.name.endswith((".pyc", ".pyo", ".lock", ".tmp")):
        return False
    if rel.name in {"runtime_events.jsonl", "first_login.txt", "ocr_review_decisions.json"}:
        return False
    return True


def main():
    OUTDIR.mkdir(exist_ok=True)
    # Enumerer uniquement les chemins autorises. Ne jamais explorer .venv,
    # caches HuggingFace, sauvegardes ou autres repertoires massifs.
    candidates = {ROOT / name for name in INCLUDE_FILES}
    for dirname in INCLUDE_DIRS:
        folder = ROOT / dirname
        if folder.is_dir():
            candidates.update(p for p in folder.rglob("*") if p.is_file())
    selected = []
    for f in candidates:
        if not f.is_file():
            continue
        rel = f.relative_to(ROOT)
        if allowed(rel) and f.stat().st_size <= MAX_FILE:
            selected.append((f, rel))
    manifest = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "files": {},
    }
    with ZipFile(OUTPUT, "w", compression=ZIP_DEFLATED, compresslevel=6) as zipf:
        for path, rel in sorted(selected, key=lambda x: str(x[1])):
            name = rel.as_posix()
            zipf.write(path, name)
            manifest["files"][name] = hashlib.sha256(path.read_bytes()).hexdigest()
        zipf.writestr("MANIFEST_SHA256.json", json.dumps(manifest, indent=2))
    print("Package :", OUTPUT)
    print("Fichiers :", len(selected))
    print("Taille Mo :", round(OUTPUT.stat().st_size / 1024 / 1024, 2))
    print("Secrets locaux exclus.")


if __name__ == "__main__":
    main()
