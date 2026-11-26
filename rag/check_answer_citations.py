
import json
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

ANSWER_FILE = (
    BASE_DIR / "data" / "retrieval"
    / "answer_qdrant_rerank.json"
)

EVIDENCE_FILE = (
    BASE_DIR / "data" / "retrieval"
    / "evidence_qdrant_rerank.json"
)

OUTPUT_FILE = (
    BASE_DIR / "data" / "retrieval"
    / "answer_qdrant_rerank_checked.json"
)

PATTERN = r"\bP\d{3}-(?:TEXT|TABLE-\d+|IMAGE-\d+(?:-OCR)?)\b"


def main():
    answer_data = json.loads(
        ANSWER_FILE.read_text(encoding="utf-8")
    )

    evidence = json.loads(
        EVIDENCE_FILE.read_text(encoding="utf-8")
    )

    response = answer_data["response"]

    declared = response.get("citations", [])

    authorized = {
        item["element_id"]
        for item in (
            evidence["text_evidence"]
            + evidence["image_evidence"]
        )
    }

    mentioned = set(
        re.findall(PATTERN, response["answer"])
    )

    invalid = (
        mentioned | set(declared)
    ) - authorized

    if invalid:
        raise ValueError(
            f"References non autorisees : {sorted(invalid)}"
        )

    missing = mentioned - set(declared)

    # Ajouter seulement les references autorisees
    # qui sont deja mentionnees dans la reponse.
    corrected = list(dict.fromkeys(
        declared + sorted(missing)
    ))

    # Ne pas remplacer les fichiers originaux.
    output = json.loads(
        json.dumps(answer_data, ensure_ascii=False)
    )

    output["response"]["citations"] = corrected

    output["citation_consistency"] = {
        "mentioned_references": sorted(mentioned),
        "missing_before_correction": sorted(missing),
        "corrected_citations": corrected,
        "identifier_consistency": True,
        "semantic_validation": "not_performed",
        "needs_human_review": bool(missing),
    }

    OUTPUT_FILE.write_text(
        json.dumps(
            output,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print("=== VERIFICATION DES CITATIONS ===")
    print("References mentionnees :", sorted(mentioned))
    print("References ajoutees :", sorted(missing))
    print("Citations finales :", corrected)
    print("Identifiants autorises : OK")
    print("Validation semantique : NON EFFECTUEE")
    print("Fichier corrige :", OUTPUT_FILE)


if __name__ == "__main__":
    main()
