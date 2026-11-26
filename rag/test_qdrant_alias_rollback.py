
import uuid

from qdrant_client import models
from qdrant_connection import connect_qdrant


def alias_target(client, alias_name):
    for alias in client.get_aliases().aliases:
        if alias.alias_name == alias_name:
            return alias.collection_name
    return None


def main():
    client = connect_qdrant()
    suffix = uuid.uuid4().hex[:12]

    prefix = "maintidoc_rollback_test_"

    collection_a = prefix + "a_" + suffix
    collection_b = prefix + "b_" + suffix
    alias_name = prefix + "alias_" + suffix

    created = []

    try:
        for name in (collection_a, collection_b):
            if client.collection_exists(name):
                raise RuntimeError("Nom de test deja utilise.")

            client.create_collection(
                collection_name=name,
                vectors_config=models.VectorParams(
                    size=2,
                    distance=models.Distance.COSINE,
                ),
            )
            created.append(name)

        # Version A initiale
        client.update_collection_aliases(
            change_aliases_operations=[
                models.CreateAliasOperation(
                    create_alias=models.CreateAlias(
                        collection_name=collection_a,
                        alias_name=alias_name,
                    )
                )
            ]
        )

        assert alias_target(client, alias_name) == collection_a
        print("ETAPE 1 : Version A active - PASS")

        # Promotion vers version B
        client.update_collection_aliases(
            change_aliases_operations=[
                models.DeleteAliasOperation(
                    delete_alias=models.DeleteAlias(
                        alias_name=alias_name,
                    )
                ),
                models.CreateAliasOperation(
                    create_alias=models.CreateAlias(
                        collection_name=collection_b,
                        alias_name=alias_name,
                    )
                ),
            ]
        )

        assert alias_target(client, alias_name) == collection_b
        print("ETAPE 2 : Promotion vers B - PASS")

        # Rollback vers version A
        client.update_collection_aliases(
            change_aliases_operations=[
                models.DeleteAliasOperation(
                    delete_alias=models.DeleteAlias(
                        alias_name=alias_name,
                    )
                ),
                models.CreateAliasOperation(
                    create_alias=models.CreateAlias(
                        collection_name=collection_a,
                        alias_name=alias_name,
                    )
                ),
            ]
        )

        assert alias_target(client, alias_name) == collection_a
        print("ETAPE 3 : Retour arriere vers A - PASS")

        print("\nTEST DE BASCULEMENT : PASS")

    finally:
        # Nettoyage limite aux ressources de CET essai.
        try:
            if alias_target(client, alias_name) is not None:
                client.update_collection_aliases(
                    change_aliases_operations=[
                        models.DeleteAliasOperation(
                            delete_alias=models.DeleteAlias(
                                alias_name=alias_name,
                            )
                        )
                    ]
                )
        except Exception as error:
            print("ATTENTION nettoyage alias :", error)

        for name in created:
            try:
                client.delete_collection(name)
                print("Collection de test supprimee :", name)
            except Exception as error:
                print(
                    "ATTENTION nettoyage collection :",
                    name,
                    error,
                )


if __name__ == "__main__":
    main()
