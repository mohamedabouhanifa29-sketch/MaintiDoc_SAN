
import json
from pathlib import Path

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
    / "evidence_qdrant_rerank.json"
)

MODEL_NAME = "BAAI/bge-reranker-v2-m3"


# ==========================================
# 2. CHARGER LES PREUVES
# ==========================================

def load_evidence():

    if not INPUT_FILE.is_file():
        raise FileNotFoundError(
            "Fichier evidence_qdrant.json introuvable. "
            "Execute d'abord fusion_qdrant.py."
        )

    evidence = json.loads(
        INPUT_FILE.read_text(encoding="utf-8")
    )

    if not isinstance(evidence, dict):
        raise ValueError("Format de preuves invalide.")

    for field in (
        "question",
        "text_evidence",
        "image_evidence",
    ):
        if field not in evidence:
            raise ValueError(
                f"Champ manquant : {field}"
            )

    return evidence


# ==========================================
# 3. PREPARER LE TEXTE DES PREUVES
# ==========================================

def format_content(content):

    if isinstance(content, str):
        return content

    return json.dumps(
        content,
        ensure_ascii=False
    )


# ==========================================
# 4. CHARGER LE RERANKER
# ==========================================

def load_reranker():

    print("Chargement BGE Reranker v2 M3...")

    model = CrossEncoder(
        MODEL_NAME,
        device="cpu",
        max_length=512,
    )

    print("Modele charge.")

    return model


# ==========================================
# 5. RECLASSER LES PREUVES TEXTUELLES
# ==========================================

def rerank_text(evidence, model):

    question = evidence["question"]
    passages = evidence["text_evidence"]

    if not passages:
        return []

    pairs = [
        (
            question,
            format_content(item.get("content", ""))
        )
        for item in passages
    ]

    scores = model.predict(
        pairs,
        batch_size=2,
        show_progress_bar=True,
    )

    reranked = []

    for original_rank, (item, score) in enumerate(
        zip(passages, scores),
        start=1
    ):

        updated = item.copy()

        updated["original_rank"] = original_rank
        updated["reranker_score"] = float(score)

        reranked.append(updated)

    reranked.sort(
        key=lambda item: item["reranker_score"],
        reverse=True,
    )

    for rank, item in enumerate(
        reranked,
        start=1
    ):
        item["reranked_rank"] = rank

    return reranked


# ==========================================
# 6. CONSERVER LES PREUVES VISUELLES
# ==========================================

def preserve_images(evidence):

    images = evidence["image_evidence"]

    return [
        item.copy()
        for item in images
    ]


# ==========================================
# 7. VERIFIER LES REFERENCES
# ==========================================

def validate_evidence(original, result):

    original_text_ids = [
        item["element_id"]
        for item in original["text_evidence"]
    ]

    result_text_ids = [
        item["element_id"]
        for item in result["text_evidence"]
    ]

    original_image_ids = [
        item["element_id"]
        for item in original["image_evidence"]
    ]

    result_image_ids = [
        item["element_id"]
        for item in result["image_evidence"]
    ]

    if sorted(original_text_ids) != sorted(result_text_ids):
        raise ValueError(
            "Des references textuelles ont ete perdues."
        )

    if original_image_ids != result_image_ids:
        raise ValueError(
            "Les preuves visuelles ont ete modifiees."
        )

    return True


# ==========================================
# 8. PROGRAMME PRINCIPAL
# ==========================================

def main():

    print("=" * 55)
    print("MAINTIDOC - FUSION QDRANT + RERANKER")
    print("=" * 55)

    evidence = load_evidence()

    print("\nQuestion :", evidence["question"])

    print(
        "Preuves textuelles :",
        len(evidence["text_evidence"])
    )

    print(
        "Preuves visuelles :",
        len(evidence["image_evidence"])
    )

    model = load_reranker()

    text_results = rerank_text(
        evidence,
        model
    )

    image_results = preserve_images(
        evidence
    )

    # Conserver les champs et metadonnees d'origine.
    output = evidence.copy()

    output["text_evidence"] = text_results
    output["image_evidence"] = image_results

    output["reranking"] = {
        "enabled": True,
        "model": MODEL_NAME,
        "text_candidates": len(text_results),
        "image_candidates": len(image_results),
        "method": "text_cross_encoder",
        "all_evidence_preserved": True,
    }

    validate_evidence(evidence, output)

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    OUTPUT_FILE.write_text(
        json.dumps(
            output,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    print("\n=== CLASSEMENT APRES RERANKING ===")

    for item in text_results:

        print(
            f"Rang {item['reranked_rank']} "
            f"| Reference {item['element_id']} "
            f"| Page {item['page']} "
            f"| Score {item['reranker_score']:.4f}"
        )

    print("\nPreuves visuelles conservees :")

    for item in image_results:
        print(
            "-",
            item["element_id"],
            "| Page",
            item["page"]
        )

    print("\nVerification des references : OK")

    print("\nResultat sauvegarde :")
    print(OUTPUT_FILE)


if __name__ == "__main__":
    main()
