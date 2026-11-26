
from qdrant_client import models
from qdrant_connection import connect_qdrant


ALIASES = {
    "maintidoc_active_text": "maintidoc_text",
    "maintidoc_active_images": "maintidoc_images",
}


def get_alias_map(client):
    return {
        item.alias_name: item.collection_name
        for item in client.get_aliases().aliases
    }


def main():
    client = connect_qdrant()

    current = get_alias_map(client)
    operations = []

    for alias, target in ALIASES.items():
        if not client.collection_exists(target):
            raise RuntimeError(
                f"Collection de production absente : {target}"
            )

        if alias in current:
            if current[alias] != target:
                raise RuntimeError(
                    f"Alias {alias} pointe deja vers "
                    f"{current[alias]}. "
                    "Aucune modification autorisee."
                )

            print(f"[OK] Alias deja configure : {alias}")
            continue

        operations.append(
            models.CreateAliasOperation(
                create_alias=models.CreateAlias(
                    collection_name=target,
                    alias_name=alias,
                )
            )
        )

    if operations:
        client.update_collection_aliases(
            change_aliases_operations=operations
        )

    final = get_alias_map(client)

    for alias, target in ALIASES.items():
        if final.get(alias) != target:
            raise RuntimeError(
                f"Verification echouee : {alias}"
            )

        print(f"[PASS] {alias} -> {target}")

    print("\nCONFIGURATION DES ALIAS : PASS")
    print("Les collections de production sont conservees.")


if __name__ == "__main__":
    main()
