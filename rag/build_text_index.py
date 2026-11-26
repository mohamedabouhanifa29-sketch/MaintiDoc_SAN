
import json
from pathlib import Path

from llama_index.core import Document, VectorStoreIndex, StorageContext
from llama_index.core.node_parser import SentenceSplitter
from llama_index.embeddings.huggingface import HuggingFaceEmbedding

BASE_DIR = Path(__file__).resolve().parent.parent
INPUT_FILE = BASE_DIR / "data" / "extracted" / "elements.json"
INDEX_DIR = BASE_DIR / "data" / "indexes" / "text"


def main():
    print("Chargement des donnees extraites...")

    elements = json.loads(INPUT_FILE.read_text(encoding="utf-8"))

    documents = []

    for element in elements:
        if element["type"] not in ("text", "table"):
            continue

        content = element["content"]

        if isinstance(content, list):
            content = "\n".join(
                " | ".join(str(cell or "") for cell in row)
                for row in content
            )

        if not content.strip():
            continue

        documents.append(
            Document(
                text=content,
                metadata={
                    "element_id": element["id"],
                    "page": element["page"],
                    "source": element["source"],
                    "type": element["type"],
                },
            )
        )

    print(f"Documents a indexer : {len(documents)}")

    print("Chargement de BGE-M3...")
    embed_model = HuggingFaceEmbedding(
        model_name="BAAI/bge-m3",
        device="cpu",
    )

    splitter = SentenceSplitter(
        chunk_size=512,
        chunk_overlap=64,
    )

    nodes = splitter.get_nodes_from_documents(documents)

    print(f"Passages crees : {len(nodes)}")
    print("Creation des embeddings et de l'index...")

    index = VectorStoreIndex(
        nodes,
        embed_model=embed_model,
        show_progress=True,
    )

    INDEX_DIR.mkdir(parents=True, exist_ok=True)
    index.storage_context.persist(persist_dir=str(INDEX_DIR))

    print("INDEX TEXTUEL CREE AVEC SUCCES")
    print(f"Emplacement : {INDEX_DIR}")


if __name__ == "__main__":
    main()
