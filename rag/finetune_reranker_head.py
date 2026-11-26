"""Adaptation experimentale de la tete du reranker BGE sur des annotations SAN.
Ne modifie jamais le reranker de production. Petit jeu: resultat NON generalisable.
"""
import argparse
import json
import sys
from pathlib import Path

import torch
from sentence_transformers import CrossEncoder

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "rag"))
from qdrant_connection import connect_qdrant

GT = ROOT / "data" / "evaluation" / "ground_truth.json"
OUT = ROOT / "models" / "reranker_candidate_head.pt"
REPORT = ROOT / "data" / "evaluation" / "finetune_experiment.json"


def samples():
    questions = json.loads(GT.read_text(encoding="utf-8"))["questions"]
    client = connect_qdrant()
    points, offset = client.scroll("maintidoc_text", limit=100, with_payload=True)
    while offset:
        batch, offset = client.scroll("maintidoc_text", limit=100, offset=offset,
                                      with_payload=True)
        points.extend(batch)
    corpus = {p.payload["element_id"]: str(p.payload.get("content", "")) for p in points}
    records = []
    for q in questions[:-1]:
        for element_id, grade in q["relevance"].items():
            if element_id not in corpus:
                continue
            records.append((q["question"], corpus[element_id][:1200], int(grade >= 2)))
    positives = [x for x in records if x[2] == 1]
    negatives = [x for x in records if x[2] == 0]
    if len(positives) < 2 or len(negatives) < 2:
        raise RuntimeError("Annotations insuffisantes pour entrainer")
    return positives, negatives


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--steps", type=int, default=1)
    args = parser.parse_args()
    if not 1 <= args.steps <= 8:
        raise SystemExit("--steps doit etre entre 1 et 8")

    pos, neg = samples()
    encoder = CrossEncoder("BAAI/bge-reranker-v2-m3", device="cpu", max_length=192)
    model = encoder.model
    head = getattr(model, "classifier", None)
    if head is None:
        raise RuntimeError("Tete de classification non accessible; entrainement annule")
    for param in model.parameters():
        param.requires_grad_(False)
    for param in head.parameters():
        param.requires_grad_(True)

    optimizer = torch.optim.AdamW(head.parameters(), lr=1e-5)
    model.train()
    losses = []
    for step in range(args.steps):
        batch = [pos[step % len(pos)], neg[step % len(neg)]]
        toks = encoder.tokenizer(
            [x[0] for x in batch], [x[1] for x in batch],
            padding=True, truncation=True, max_length=192,
            return_tensors="pt",
        )
        labels = torch.tensor([x[2] for x in batch], dtype=torch.float32)
        logits = model(**toks).logits.reshape(-1)
        loss = torch.nn.functional.binary_cross_entropy_with_logits(logits, labels)
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
        losses.append(float(loss.item()))
        print(f"[TRAIN] Step {step + 1} loss={losses[-1]:.4f}", flush=True)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    torch.save(head.state_dict(), OUT)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps({
        "status": "EXPERIMENTAL_HEAD_ONLY",
        "pretrained": "BAAI/bge-reranker-v2-m3",
        "training_questions": 3,
        "held_out_questions": 1,
        "training_pairs": len(pos) + len(neg),
        "steps": args.steps,
        "losses": losses,
        "head_path": str(OUT),
        "production_modified": False,
        "warning": "Jeu minuscule, candidat non valide pour production.",
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Candidat tete enregistre :", OUT)


if __name__ == "__main__":
    main()
