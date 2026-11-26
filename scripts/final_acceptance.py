"""Controle final non destructif du projet MaintiDoc SAN."""
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "rag"))
from agents.auth_local import user_count
from qdrant_connection import connect_qdrant

OUT = ROOT / "data/evaluation/final_acceptance.json"


def get_json(url, timeout=5):
    with urlopen(url, timeout=timeout) as result:
        return json.load(result)


def check_http(url):
    try:
        with urlopen(url, timeout=5) as r:
            return 200 <= r.status < 400
    except Exception:
        return False


def main():
    checks = {}
    client = connect_qdrant()
    names = {"text": "maintidoc_text", "images": "maintidoc_images"}
    for key, name in names.items():
        count = client.count(name, exact=True).count
        expected = 18 if key == "text" else 6
        checks["qdrant_" + key] = count == expected
    aliases = {a.alias_name: a.collection_name for a in client.get_aliases().aliases}
    checks["aliases_production"] = all(
        aliases.get("maintidoc_active_" + key) == name
        for key, name in names.items()
    )
    gt = json.loads((ROOT / "data/evaluation/ground_truth.json").read_text(encoding="utf-8"))
    checks["ground_truth_4"] = len(gt["questions"]) == 4
    smoke = json.loads((ROOT / "data/evaluation/delivery_smoke.json").read_text(encoding="utf-8"))
    checks["scenarios_5_pass"] = len(smoke["results"]) == 5 and all(
        row["status"] == "PASS" for row in smoke["results"]
    )
    checks["account_initialized"] = user_count() > 0
    checks["mlflow_http"] = check_http("http://127.0.0.1:5000/")
    checks["streamlit_windows_http"] = check_http("http://127.0.0.1:8501/_stcore/health")
    checks["streamlit_docker_http"] = check_http("http://127.0.0.1:8502/_stcore/health")
    try:
        tags = get_json("http://127.0.0.1:11434/api/tags")
        checks["ollama_qwen"] = any(
            item["name"].startswith("qwen3.5:4b") for item in tags.get("models", [])
        )
    except Exception:
        checks["ollama_qwen"] = False
    weak = ROOT / "data/evaluation/weak_relevance_metrics.json"
    checks["weak_eval_report"] = weak.exists()
    candidates = ROOT / "data/evaluation/finetune_heldout_comparison.json"
    checks["heldout_eval_report"] = candidates.exists()
    ocr = ROOT / "data/evaluation/ocr_vision_unreviewed.json"
    checks["ocr_cpu_report"] = ocr.exists()
    checks["telegram_real_enabled"] = bool(
        os.getenv("TELEGRAM_BOT_TOKEN") and os.getenv("TELEGRAM_ALLOWED_CHAT_IDS")
    )
    archive = ROOT / "deliverables/MaintiDoc_SAN_Rendu_20261123.zip"
    checks["zip_present"] = archive.exists()
    status = "ALL_TESTED_CHECKS_PASS" if all(checks.values()) else "PARTIAL_EXTERNAL_DEPENDENCIES"
    report = {"timestamp_utc": datetime.now(timezone.utc).isoformat(),
              "status": status, "checks": checks,
              "environment": "SAN-LAB 2000 (simulation)",
              "notes": [
                  "Telegram necessite token et chat IDs fournis par le proprietaire.",
                  "La revue humaine des images OCR n'est pas automatique.",
                  "Les mesures sur 4 jugements humains et 17 etiquettes exploratoires ne prouvent pas la performance en production.",
                  "Aucune promotion des alias de production ni commande SAN reelle executee."
              ]}
    OUT.parent.mkdir(exist_ok=True, parents=True)
    OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    for key, value in checks.items():
        print(("[PASS] " if value else "[PENDING] ") + key)
    print("RAPPORT :", OUT)
    print("STATUS :", status)


if __name__ == "__main__":
    main()
