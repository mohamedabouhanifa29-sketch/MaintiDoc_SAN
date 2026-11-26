
import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

EVAL_DIR = BASE_DIR / "data" / "evaluation"

METRICS_FILE = EVAL_DIR / "metrics.json"
GROUND_TRUTH_FILE = EVAL_DIR / "ground_truth.json"
ELEMENTS_FILE = BASE_DIR / "data" / "extracted" / "elements.json"

OUTPUT_FILE = EVAL_DIR / "audit_annotations.txt"


def main():
    metrics = json.loads(
        METRICS_FILE.read_text(encoding="utf-8")
    )

    ground_truth = json.loads(
        GROUND_TRUTH_FILE.read_text(encoding="utf-8")
    )

    elements = json.loads(
        ELEMENTS_FILE.read_text(encoding="utf-8")
    )

    by_id = {
        item["id"]: item
        for item in elements
    }

    annotations = {
        item["id"]: item["relevance"]
        for item in ground_truth["questions"]
    }

    lines = []

    for result in metrics:
        lines.append("=" * 65)
        lines.append("QUESTION : " + result["question"])

        relevance = annotations[result["id"]]

        candidates = list(dict.fromkeys(
            result["initial_ranking"]
            + result["reranked_ranking"]
        ))

        missing = [
            ref for ref in candidates
            if ref not in relevance
        ]

        lines.append(
            f"REFERENCES NON ANNOTEES : {len(missing)}"
        )

        for ref in missing:
            item = by_id.get(ref)

            lines.append("\n" + "-" * 50)
            lines.append("REFERENCE : " + str(ref))

            if item is None:
                lines.append("ELEMENT INTROUVABLE")
                continue

            lines.append("PAGE : " + str(item["page"]))
            lines.append("TYPE : " + str(item["type"]))

            content = item.get("content", "")

            if not isinstance(content, str):
                content = json.dumps(
                    content,
                    ensure_ascii=False,
                    indent=2
                )

            lines.append("CONTENU :")
            lines.append(content)

    OUTPUT_FILE.write_text(
        "\n".join(lines),
        encoding="utf-8"
    )

    print("Audit cree avec succes !")
    print("Fichier :", OUTPUT_FILE)


if __name__ == "__main__":
    main()
