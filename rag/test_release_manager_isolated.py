"""Exerce le gestionnaire reel avec DEUX ALIAS UNIQUES, jamais les alias actifs."""
import uuid
from qdrant_client import models
from qdrant_connection import connect_qdrant
import manage_qdrant_release as manager


def all_aliases(client):
    return {a.alias_name: a.collection_name for a in client.get_aliases().aliases}


def main():
    client = connect_qdrant()
    plan = manager.read_json(manager.PLAN_PATH)
    source, target = manager.preflight(client, plan)
    real = dict(manager.ALIASES)
    initial = all_aliases(client)
    suffix = uuid.uuid4().hex[:10]
    temp = {"text": "maintidoc_test_release_text_" + suffix,
            "images": "maintidoc_test_release_images_" + suffix}
    created = False
    try:
        client.update_collection_aliases(change_aliases_operations=[
            models.CreateAliasOperation(create_alias=models.CreateAlias(
                alias_name=temp[key], collection_name=source[key]
            )) for key in ("text", "images")
        ])
        created = True
        manager.ALIASES = temp
        manager.check_aliases(client, source)
        manager.switch_aliases(client, source, target)
        manager.check_aliases(client, target)
        print("[PASS] Promotion gestionnaire sur alias isoles")
        manager.switch_aliases(client, target, source)
        manager.check_aliases(client, source)
        print("[PASS] Rollback gestionnaire sur alias isoles")
        current = all_aliases(client)
        for key, alias in real.items():
            assert current.get(alias) == initial[alias], alias
        print("[PASS] Alias reels intacts")
    finally:
        manager.ALIASES = real
        current = all_aliases(client)
        operations = [
            models.DeleteAliasOperation(delete_alias=models.DeleteAlias(alias_name=name))
            for name in temp.values() if name in current
        ]
        if operations:
            client.update_collection_aliases(change_aliases_operations=operations)
        assert not any(name in all_aliases(client) for name in temp.values())
        print("[PASS] Nettoyage alias temporaires")
    print("GESTIONNAIRE ISOLE : PASS")


if __name__ == "__main__":
    main()
