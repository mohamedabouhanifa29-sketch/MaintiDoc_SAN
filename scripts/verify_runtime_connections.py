"""Controle en lecture seule de Qdrant et Ollama depuis l'hote ou Docker."""
import json
import os
from urllib.request import urlopen

QDRANT = os.environ.get("QDRANT_URL", "http://127.0.0.1:6333").rstrip("/")
OLLAMA = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")


def get_json(url):
    with urlopen(url, timeout=12) as result:
        return json.load(result)


def main():
    collections = get_json(QDRANT + "/collections")
    names = {x["name"] for x in collections["result"]["collections"]}
    required = {"maintidoc_text", "maintidoc_images"}
    if not required.issubset(names):
        raise RuntimeError("Collections Qdrant absentes : " + str(required - names))
    print("[PASS] Qdrant", sorted(required))
    tags = get_json(OLLAMA + "/api/tags")
    installed = [item.get("name", "") for item in tags.get("models", [])]
    if not any(name.startswith("qwen3.5:4b") for name in installed):
        raise RuntimeError("Ollama accessible, mais modele qwen3.5:4b absent")
    print("[PASS] Ollama qwen3.5:4b accessible")
    print("[PASS] Connexions runtime")


if __name__ == "__main__":
    main()
