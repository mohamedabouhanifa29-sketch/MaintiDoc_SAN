
import json
from pathlib import Path

import numpy as np
from sentence_transformers import CrossEncoder


# ==========================================
# 1. CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

INPUT_FILE = (
    BASE_DIR / "data" / "retrieval"
    / "evidence_qdrant.json"
)

OUTPUT_FILE = (
    BASE_DIR / "data" / "retrieval"
    / "reranker_results.json"
)

MODEL_NAME = "BAAI/bge-reranker-v2-m3"


# ==========================================
# 2. CHARGEMENT DES PREUVES
# ==========================================

def load_evidence():

    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            "evidence_qdrant.json introuvable. "
            "Execute d'abord fusion_qdrant.py."
        )

    evidence = json.loads(
        INPUT_FILE.read_text(encoding="utf-8")
    )

    question = evidence["question"]
    passages = evidence["text_evidence"]

    if not passages:
        raise ValueError(
            "Aucune preuve textuelle disponible."
        )

    return question, passages


# ==========================================
# 3. CHARGEMENT DU RERANKER
# ==========================================

def load_reranker():

    print("Chargement du reranker multilingue...")

    model = CrossEncoder(
        MODEL_NAME,
        device="cpu",
        max_length=512,
    )

    print("Reranker charge avec succes.")

    return model


# ==========================================
# 4. CALCUL DES SCORES
# ==========================================

def rerank_passages(model, question, passages):

    pairs = [
        (question, str(item["content"]))
        for item in passages
    ]

    print(
        f"Evaluation de {len(pairs)} passages..."
    )

    scores = model.predict(
        pairs,
        batch_size=2,
        show_progress_bar=True,
    )

    results = []

    for item, score in zip(passages, scores):

        results.append({
            "element_id": item["element_id"],
            "page": item["page"],
            "source": item["source"],
            "bge_score": float(item["score"]),
            "reranker_score": float(score),
            "content": item["content"],
        })

    results.sort(
        key=lambda item: item["reranker_score"],
        reverse=True,
    )

    return results


# ==========================================
# 5. AFFICHAGE DE LA COMPARAISON
# ==========================================

def display_results(question, original, reranked):

    print("\n" + "=" * 55)
    print("QUESTION :", question)
    print("=" * 55)

    print("\n=== CLASSEMENT INITIAL BGE-M3 ===")

    for rank, item in enumerate(original, start=1):

        print(
            f"{rank}. {item['element_id']} "
            f"| Page {item['page']} "
            f"| Score : {item['score']:.4f}"
        )

    print("\n=== CLASSEMENT APRES RERANKING ===")

    for rank, item in enumerate(reranked, start=1):

        print(
            f"{rank}. {item['element_id']} "
            f"| Page {item['page']} "
            f"| Reranker : {item['reranker_score']:.4f}"
        )

        print(
            "Extrait :",
            str(item["content"])[:250].replace("\n", " ")
        )

        print("-" * 45)


# ==========================================
# 6. PROGRAMME PRINCIPAL
# ==========================================

def main():

    question, passages = load_evidence()

    print("Question :", question)
    print("Passages candidats :", len(passages))

    model = load_reranker()

    reranked = rerank_passages(
        model,
        question,
        passages,
    )

    display_results(
        question,
        passages,
        reranked,
    )

    output = {
        "question": question,
        "model": MODEL_NAME,
        "results": reranked,
    }

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    OUTPUT_FILE.write_text(
        json.dumps(
            output,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print(
        "\nResultats sauvegardes :",
        OUTPUT_FILE,
    )


if __name__ == "__main__":
    main()
