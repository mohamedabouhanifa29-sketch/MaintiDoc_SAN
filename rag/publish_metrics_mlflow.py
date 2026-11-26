"""Envoi facultatif des metriques du RAG vers le serveur MLflow REST local."""
import json
import os
import time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "evaluation" / "staging_metrics_comparison.json"
TRACKING_URL = os.environ.get("MLFLOW_TRACKING_URI", "http://127.0.0.1:5000").rstrip("/")


def request(endpoint, payload):
    url = TRACKING_URL + "/api/2.0/mlflow/" + endpoint
    method = "GET" if endpoint == "experiments/get-by-name" else "POST"
    if method == "GET":
        url += "?" + urlencode(payload)
        data = None
    else:
        data = json.dumps(payload).encode("utf-8")
    req = Request(url, data=data,
                  headers={"Content-Type": "application/json"}, method=method)
    try:
        with urlopen(req, timeout=15) as response:
            return json.load(response)
    except HTTPError as error:
        raise RuntimeError(f"MLflow {endpoint}: HTTP {error.code} {error.read(300)}") from error


def main():
    report = json.loads(DATA.read_text(encoding="utf-8"))
    name = "MaintiDoc-RAG-SAN"
    try:
        experiment = request("experiments/get-by-name", {"experiment_name": name})
        experiment_id = experiment["experiment"]["experiment_id"]
    except RuntimeError as error:
        if b"RESOURCE_DOES_NOT_EXIST" not in str(error).encode("utf-8"):
            raise
        experiment_id = request("experiments/create", {"name": name})["experiment_id"]

    run_id = request("runs/create", {"experiment_id": experiment_id,
                                    "run_name": "staging_vs_production"})["run"]["info"]["run_id"]
    timestamp = int(time.time() * 1000)
    metrics = []
    for name, results in (
        ("prod", report["production_after"]),
        ("staging", report["staging_after"]),
    ):
        for key, value in results.items():
            metrics.append({"key": f"{name}_{key.replace('@', '_at_')}",
                            "value": float(value), "timestamp": timestamp, "step": 0})
    request("runs/log-batch", {"run_id": run_id, "metrics": metrics})
    request("runs/update", {"run_id": run_id, "status": "FINISHED"})
    print("[PASS] MLflow run =", run_id)
    print("UI :", TRACKING_URL)


if __name__ == "__main__":
    main()
