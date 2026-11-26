
from pathlib import Path
import json
import pymupdf

# Chemins du projet
BASE_DIR = Path(__file__).resolve().parent.parent
PDF_PATH = BASE_DIR / "data" / "documents" / "Manuel_Maintenance_SAN_Projet_Integrateur.pdf"
OUTPUT_DIR = BASE_DIR / "data" / "extracted"
IMAGES_DIR = OUTPUT_DIR / "images"


def extract_pdf():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)

    if not PDF_PATH.exists():
        raise FileNotFoundError(f"PDF introuvable : {PDF_PATH}")

    elements = []
    statistics = {"pages": 0, "textes": 0, "tableaux": 0, "images": 0}

    with pymupdf.open(PDF_PATH) as document:
        statistics["pages"] = len(document)

        for page_index, page in enumerate(document):
            page_number = page_index + 1
            print(f"Traitement de la page {page_number}...")

            # 1. Extraction du texte
            text = page.get_text("text").strip()
            if text:
                elements.append({
                    "id": f"P{page_number:03d}-TEXT",
                    "type": "text",
                    "page": page_number,
                    "source": PDF_PATH.name,
                    "content": text
                })
                statistics["textes"] += 1

            # 2. Extraction des tableaux
            for table_index, table in enumerate(page.find_tables().tables, start=1):
                elements.append({
                    "id": f"P{page_number:03d}-TABLE-{table_index}",
                    "type": "table",
                    "page": page_number,
                    "source": PDF_PATH.name,
                    "content": table.extract()
                })
                statistics["tableaux"] += 1

            # 3. Extraction des images intégrées
            for image_index, image in enumerate(
                page.get_images(full=True), start=1
            ):
                xref = image[0]
                image_data = document.extract_image(xref)
                extension = image_data["ext"]
                filename = f"page_{page_number:03d}_image_{image_index}.{extension}"
                image_path = IMAGES_DIR / filename
                image_path.write_bytes(image_data["image"])

                elements.append({
                    "id": f"P{page_number:03d}-IMAGE-{image_index}",
                    "type": "image",
                    "page": page_number,
                    "source": PDF_PATH.name,
                    "path": str(image_path.relative_to(BASE_DIR))
                })
                statistics["images"] += 1

    output_file = OUTPUT_DIR / "elements.json"
    output_file.write_text(
        json.dumps(elements, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    print("\n=== EXTRACTION TERMINEE ===")
    print(json.dumps(statistics, indent=2, ensure_ascii=False))
    print(f"Résultats : {output_file}")


if __name__ == "__main__":
    extract_pdf()
