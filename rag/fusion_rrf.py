
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch
import open_clip

from llama_index.core import StorageContext, load_index_from_storage
from llama_index.embeddings.huggingface import HuggingFaceEmbedding

BASE_DIR = Path(__file__).resolve().parent.parent
TEXT_DIR = BASE_DIR / "data/indexes/text"
IMAGE_DIR = BASE_DIR / "data/indexes/images"
K = 60


def unique_pages(results):
    """Conserver chaque page une seule fois, dans l'ordre."""
    pages = []
    for page in results:
        if page not in pages:
            pages.append(page)
    return pages



def rrf_fusion(text_pages, image_pages):
    """Fusion RRF pondérée : texte 2, image 1."""
    scores = defaultdict(float)

    for rank, page in enumerate(unique_pages(text_pages), start=1):
        scores[page] += 2.0 / (K + rank)

    for rank, page in enumerate(unique_pages(image_pages), start=1):
        scores[page] += 1.0 / (K + rank)

    return sorted(
        scores.items(),
        key=lambda x: (-x[1], x[0])
    )



def main():
    device = "cuda" if torch.cuda.is_available() else "cpu"

    print("Chargement de BGE-M3...")
    embedding = HuggingFaceEmbedding(
        model_name="BAAI/bge-m3",
        device="cpu",
    )

    storage = StorageContext.from_defaults(
        persist_dir=str(TEXT_DIR)
    )
    index = load_index_from_storage(
        storage, embed_model=embedding
    )
    retriever = index.as_retriever(similarity_top_k=10)

    print("Chargement de CLIP...")
    clip_model, _, _ = open_clip.create_model_and_transforms(
        "ViT-B-32",
        pretrained="openai",
        device=device,
    )
    clip_model.eval()
    tokenizer = open_clip.get_tokenizer("ViT-B-32")

    vectors = np.load(IMAGE_DIR / "vectors.npy")
    metadata = json.loads(
        (IMAGE_DIR / "metadata.json").read_text(encoding="utf-8")
    )

    assert len(vectors) == len(metadata)

    while True:
        question = input("\nQuestion (ou quit) : ").strip()

        if question.lower() in ("quit", "q", "exit"):
            break
        if not question:
            continue

        # Recherche textuelle
        text_results = retriever.retrieve(question)
        text_pages = unique_pages([
            int(result.node.metadata["page"])
            for result in text_results
        ])

        # Recherche visuelle
        visual_query = input(
            "Description visuelle en anglais (Entree = meme question) : "
        ).strip() or question

        tokens = tokenizer([visual_query]).to(device)

        with torch.no_grad():
            vector = clip_model.encode_text(tokens)
            vector = vector / vector.norm(dim=-1, keepdim=True)

        image_scores = vectors @ vector.cpu().numpy()[0]
        image_order = np.argsort(image_scores)[::-1]

        image_pages = unique_pages([
            int(metadata[int(i)]["page"])
            for i in image_order
        ])

        # Fusion RRF
        fused = rrf_fusion(text_pages, image_pages)

        # Sauvegarde des preuves pour le futur RAG
        evidence = {
            "question": question,
            "visual_query": visual_query,
            "text_evidence": [],
            "image_evidence": [],
            "rrf_pages": [],
        }

        # Recuperer les 5 meilleurs passages textuels
        for result in text_results[:5]:
            meta = result.node.metadata

            evidence["text_evidence"].append({
                "element_id": meta.get("element_id"),
                "page": meta.get("page"),
                "source": meta.get("source"),
                "score": float(result.score or 0),
                "content": result.node.get_content(),
            })

        # Recuperer les 3 meilleures images
        for i in image_order[:3]:
            item = metadata[int(i)]

            evidence["image_evidence"].append({
                "element_id": item["element_id"],
                "page": item["page"],
                "source": item["source"],
                "path": item["path"],
                "score": float(image_scores[int(i)]),
            })

        # Enregistrer le classement RRF
        evidence["rrf_pages"] = [
            {"page": page, "score": score}
            for page, score in fused
        ]

        # Sauvegarde JSON
        output_dir = BASE_DIR / "data" / "retrieval"
        output_dir.mkdir(parents=True, exist_ok=True)

        output_file = output_dir / "evidence.json"

        output_file.write_text(
            json.dumps(evidence, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        print(f"\nPreuves sauvegardees : {output_file}")

        print("\nPAGES TEXTE :", text_pages)
        print("PAGES IMAGE :", image_pages)
        print("\n=== CLASSEMENT RRF ===")

        for rank, (page, score) in enumerate(fused[:5], 1):
            sources = []
            if page in text_pages:
                sources.append("BGE-M3")
            if page in image_pages:
                sources.append("CLIP")

            print(
                f"{rank}. Page {page} | "
                f"RRF : {score:.6f} | "
                f"Sources : {', '.join(sources)}"
            )


if __name__ == "__main__":
    main()
