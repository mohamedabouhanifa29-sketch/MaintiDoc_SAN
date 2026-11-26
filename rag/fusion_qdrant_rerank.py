
import json
import time
from pathlib import Path

from sentence_transformers import CrossEncoder


# ==========================================
# CONFIGURATION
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

PROFILE_FILE = (
    BASE_DIR / "data" / "evaluation"
    / "reranker_breakdown.json"
)

MODEL_NAME = "BAAI/bge-reranker-v2-m3"

DEVICE = "cpu"
MAX_LENGTH = 512
BATCH_SIZE = 2


# ==========================================
# CHARGEMENT DES PREUVES
# ==========================================

def load_evidence():
    if not INPUT_FILE.is_file():
        raise FileNotFoundError(
            "Fichier evidence_qdrant.json introuvable."
        )

    evidence = json.loads(
        INPUT_FILE.read_text(encoding="utf-8")
    )

    if not isinstance(evidence, dict):
        raise ValueError("Format de preuves invalide.")

    if not isinstance(evidence.get("question"), str):
        raise ValueError("Question invalide.")

    for field in ("text_evidence", "image_evidence"):
        if not isinstance(evidence.get(field), list):
            raise ValueError(
                f"Champ de preuves invalide : {field}"
            )

    return evidence


# ==========================================
# PREPARATION DU TEXTE
# ==========================================

def format_content(content):
    if isinstance(content, str):
        return content

    return json.dumps(
        content,
        ensure_ascii=False,
    )


# ==========================================
# CHARGEMENT DU MODELE
# ==========================================

def load_reranker():
    print("Chargement BGE Reranker v2 M3...")

    start = time.perf_counter()

    model = CrossEncoder(
        MODEL_NAME,
        device=DEVICE,
        max_length=MAX_LENGTH,
    )

    duration = time.perf_counter() - start

    print(
        f"Modele charge en {duration:.3f} s"
    )

    return model, duration


# ==========================================
# RERANKING TEXTUEL
# ==========================================

def rerank_text(evidence, model):
    question = evidence["question"]
    passages = evidence["text_evidence"]

    if not passages:
        return [], 0.0

    pairs = [
        (
            question,
            format_content(item.get("content", "")),
        )
        for item in passages
    ]

    print(
        f"Calcul des scores sur {len(pairs)} passages..."
    )

    start = time.perf_counter()

    scores = model.predict(
        pairs,
        batch_size=BATCH_SIZE,
        show_progress_bar=False,
    )

    prediction_duration = (
        time.perf_counter() - start
    )

    reranked = []

    for original_rank, (item, score) in enumerate(
        zip(passages, scores),
        start=1,
    ):
        updated = item.copy()

        updated["original_rank"] = original_rank
        updated["reranker_score"] = float(score)

        reranked.append(updated)

    reranked.sort(
        key=lambda item: item["reranker_score"],
        reverse=True,
    )

    # Une question demandant explicitement une figure doit conserver sa
    # transcription OCR humaine parmi les cinq preuves fournies a Qwen.
    # Aucune modification pour les questions normales.
    targeted = [item for item in reranked
                if item.get("retrieval_strategy") == "verified_ocr_explicit_figure"]
    if targeted:
        remaining = [item for item in reranked
                     if item.get("retrieval_strategy") != "verified_ocr_explicit_figure"]
        reranked = targeted + remaining

    for rank, item in enumerate(reranked, start=1):
        item["reranked_rank"] = rank

    print(
        f"Scores calcules en "
        f"{prediction_duration:.3f} s"
    )

    return reranked, prediction_duration


# ==========================================
# PREUVES VISUELLES
# ==========================================

def preserve_images(evidence):
    return [
        item.copy()
        for item in evidence["image_evidence"]
    ]


# ==========================================
# VALIDATION DES REFERENCES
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
# PROGRAMME PRINCIPAL
# ==========================================

def main():
    total_start = time.perf_counter()

    print("=" * 55)
    print("MAINTIDOC SAN - PROFILAGE BGE RERANKER")
    print("=" * 55)

    evidence = load_evidence()

    print("Question :", evidence["question"])
    print(
        "Preuves textuelles :",
        len(evidence["text_evidence"]),
    )
    print(
        "Preuves visuelles :",
        len(evidence["image_evidence"]),
    )

    model_load_seconds = 0.0
    prediction_seconds = 0.0

    if evidence["text_evidence"]:
        model, model_load_seconds = load_reranker()

        text_results, prediction_seconds = rerank_text(
            evidence,
            model,
        )
    else:
        print(
            "Aucune preuve textuelle : "
            "chargement du reranker evite."
        )
        text_results = []

    image_results = preserve_images(evidence)

    output = evidence.copy()

    output["text_evidence"] = text_results
    output["image_evidence"] = image_results

    output["reranking"] = {
        "enabled": bool(evidence["text_evidence"]),
        "model": MODEL_NAME,
        "text_candidates": len(text_results),
        "image_candidates": len(image_results),
        "method": "text_cross_encoder",
        "all_evidence_preserved": True,
    }

    validate_evidence(evidence, output)

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    OUTPUT_FILE.write_text(
        json.dumps(
            output,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    total_seconds = (
        time.perf_counter() - total_start
    )

    other_seconds = max(
        0.0,
        total_seconds
        - model_load_seconds
        - prediction_seconds,
    )

    profile = {
        "model": MODEL_NAME,
        "device": DEVICE,
        "batch_size": BATCH_SIZE,
        "max_length": MAX_LENGTH,
        "text_candidates": len(text_results),
        "image_candidates": len(image_results),
        "model_load_seconds": round(
            model_load_seconds, 3
        ),
        "prediction_seconds": round(
            prediction_seconds, 3
        ),
        "other_seconds": round(
            other_seconds, 3
        ),
        "total_seconds": round(
            total_seconds, 3
        ),
        "all_evidence_preserved": True,
    }

    PROFILE_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    PROFILE_FILE.write_text(
        json.dumps(
            profile,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print("\n=== CLASSEMENT FINAL ===")

    for item in text_results:
        print(
            f"Rang {item['reranked_rank']} "
            f"| Reference {item['element_id']} "
            f"| Page {item['page']} "
            f"| Score {item['reranker_score']:.4f}"
        )

    print("\n=== PERFORMANCE ===")
    print(
        "Chargement du modele :",
        profile["model_load_seconds"],
        "s",
    )
    print(
        "Calcul des scores :",
        profile["prediction_seconds"],
        "s",
    )
    print(
        "Autres traitements :",
        profile["other_seconds"],
        "s",
    )
    print(
        "Duree totale :",
        profile["total_seconds"],
        "s",
    )
    print("References conservees : OK")
    print("Rapport :", PROFILE_FILE)
    print("Resultat :", OUTPUT_FILE)


if __name__ == "__main__":
    main()
