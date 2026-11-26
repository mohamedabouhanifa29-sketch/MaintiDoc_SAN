
import re


ALIASES = {
    "text": "maintidoc_active_text",
    "images": "maintidoc_active_images",
}

PRODUCTION_PAIR = (
    "maintidoc_text",
    "maintidoc_images",
)


def get_version(text_collection, image_collection):
    pair = (text_collection, image_collection)

    if pair == PRODUCTION_PAIR:
        return "production_v1"

    text_match = re.fullmatch(
        r"maintidoc_stage_text_([0-9a-f]{12})",
        text_collection,
    )

    image_match = re.fullmatch(
        r"maintidoc_stage_images_([0-9a-f]{12})",
        image_collection,
    )

    if (
        text_match
        and image_match
        and text_match.group(1) == image_match.group(1)
    ):
        return f"staging_{text_match.group(1)}"

    raise RuntimeError(
        "Versions Qdrant incoherentes. "
        f"Texte={text_collection}, "
        f"Images={image_collection}. "
        "Recherche interrompue."
    )


def pin_collections(client):
    aliases = {
        item.alias_name: item.collection_name
        for item in client.get_aliases().aliases
    }

    text_collection = aliases.get(ALIASES["text"])
    image_collection = aliases.get(ALIASES["images"])

    if not text_collection or not image_collection:
        raise RuntimeError(
            "Alias Qdrant manquant. "
            "Recherche interrompue."
        )

    version = get_version(
        text_collection,
        image_collection,
    )

    for collection in (
        text_collection,
        image_collection,
    ):
        if not client.collection_exists(collection):
            raise RuntimeError(
                f"Collection physique absente : {collection}"
            )

    return {
        "text": text_collection,
        "images": image_collection,
        "version": version,
    }
