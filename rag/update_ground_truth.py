
import json
import shutil
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

EVAL_DIR = BASE_DIR / "data" / "evaluation"
GROUND_TRUTH = EVAL_DIR / "ground_truth.json"
METRICS = EVAL_DIR / "metrics.json"

NEW_ANNOTATIONS = {
    "EVAL-001": {
        "P004-TABLE-1": 1,
        "P006-TEXT": 3,
        "P007-TABLE-1": 0,
        "P006-TABLE-1": 1,
        "P009-TEXT": 0,
    },
    "EVAL-002": {
        "P002-TEXT": 1,
        "P004-TEXT": 0,
        "P002-TABLE-1": 1,
        "P007-TABLE-2": 1,
        "P009-TEXT": 1,
    },
    "EVAL-003": {
        "P006-TEXT": 1,
        "P007-TABLE-2": 0,
        "P002-TEXT": 0,
        "P002-TABLE-1": 0,
        "P009-TEXT": 1,
    },
    "EVAL-004": {
        "P009-TEXT": 1,
        "P001-TEXT": 0,
        "P003-TABLE-1": 0,
        "P004-TABLE-1": 0,
        "P002-TEXT": 1,
        "P003-TEXT": 2,
    },
}


def main():
    data = json.loads(
        GROUND_TRUTH.read_text(encoding="utf-8")
    )

    metrics = json.loads(
        METRICS.read_text(encoding="utf-8")
    )

    questions = {
        q["id"]: q
        for q in data["questions"]
    }

    added = 0

    for question_id, annotations in NEW_ANNOTATIONS.items():

        if question_id not in questions:
            raise ValueError(
                f"Question introuvable : {question_id}"
            )

        relevance = questions[question_id]["relevance"]

        for ref, grade in annotations.items():
            if ref in relevance:
                if relevance[ref] != grade:
                    raise ValueError(
                        f"Conflit pour {question_id} / {ref}"
                    )
                continue

            relevance[ref] = grade
            added += 1

    # Verifier toutes les references candidates.
    for result in metrics:

        question_id = result["id"]
        relevance = questions[question_id]["relevance"]

        candidates = set(
            result["initial_ranking"]
            + result["reranked_ranking"]
        )

        missing = candidates - set(relevance)

        if missing:
            raise ValueError(
                f"Annotations manquantes pour "
                f"{question_id} : {sorted(missing)}"
            )

    # Sauvegarder l'ancienne version.
    backup = EVAL_DIR / "ground_truth_backup.json"

    shutil.copy2(GROUND_TRUTH, backup)

    data["version"] = "1.2"

    GROUND_TRUTH.write_text(
        json.dumps(
            data,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    print("=== GROUND TRUTH MIS A JOUR ===")
    print("Annotations ajoutees :", added)
    print("Questions :", len(data["questions"]))
    print("Version :", data["version"])
    print("Sauvegarde :", backup)
    print("Toutes les references candidates sont annotees.")


if __name__ == "__main__":
    main()
