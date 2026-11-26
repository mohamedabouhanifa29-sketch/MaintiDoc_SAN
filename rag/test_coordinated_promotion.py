
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from qdrant_client import models
from qdrant_connection import connect_qdrant
from qdrant_version_pin import get_version


ROOT = Path(__file__).resolve().parent.parent

STAGING_FILE = (
    ROOT / "data/evaluation/staging_indexes.json"
)

VALIDATION_FILE = (
    ROOT / "data/evaluation/staging_validation.json"
)

REPORT_FILE = (
    ROOT / "data/evaluation/coordinated_promotion_test.json"
)

PRODUCTION = {
    "text": "maintidoc_text",
    "images": "maintidoc_images",
}

ACTIVE_ALIASES = {
    "text": "maintidoc_active_text",
    "images": "maintidoc_active_images",
}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def alias_map(client):
    return {
        item.alias_name: item.collection_name
        for item in client.get_aliases().aliases
    }


def create_operation(alias, collection):
    return models.CreateAliasOperation(
        create_alias=models.CreateAlias(
            alias_name=alias,
            collection_name=collection,
        )
    )


def delete_operation(alias):
    return models.DeleteAliasOperation(
        delete_alias=models.DeleteAlias(
            alias_name=alias,
        )
    )


def verify_pair(client, aliases, targets):
    current = alias_map(client)

    for category in ("text", "images"):
        name = aliases[category]
        expected = targets[category]
        actual = current.get(name)

        if actual != expected:
            raise AssertionError(
                f"{name}: attendu={expected}, "
                f"obtenu={actual}"
            )

    return get_version(
        current[aliases["text"]],
        current[aliases["images"]],
    )


def switch_pair(client, aliases, targets):
    # Une unique operation Qdrant pour
    # les deux alias de cette paire.
    operations = []

    for category in ("text", "images"):
        operations.append(
            delete_operation(aliases[category])
        )
        operations.append(
            create_operation(
                aliases[category],
                targets[category],
            )
        )

    client.update_collection_aliases(
        change_aliases_operations=operations
    )

    return verify_pair(client, aliases, targets)


def main():
    staging_report = read_json(STAGING_FILE)
    validation = read_json(VALIDATION_FILE)

    if staging_report.get("status") != "STAGING_READY":
        raise RuntimeError("Staging non pret.")

    if validation.get("status") != "PASS":
        raise RuntimeError("Staging non valide.")

    staging = staging_report["collections"]

    for category in ("text", "images"):
        if (
            validation["collections"][category]["collection"]
            != staging[category]
        ):
            raise RuntimeError(
                f"Rapports incoherents : {category}"
            )

    expected_version = get_version(
        staging["text"],
        staging["images"],
    )

    client = connect_qdrant()

    for name in (
        *PRODUCTION.values(),
        *staging.values(),
    ):
        if not client.collection_exists(name):
            raise RuntimeError(
                f"Collection absente : {name}"
            )

    # Protection : confirmer que les alias
    # reels sont encore sur production_v1.
    original_aliases = alias_map(client)

    for category in ("text", "images"):
        active = ACTIVE_ALIASES[category]
        expected = PRODUCTION[category]

        if original_aliases.get(active) != expected:
            raise RuntimeError(
                f"Alias actif inattendu : {active}. "
                "Test annule."
            )

    suffix = uuid.uuid4().hex[:12]

    test_aliases = {
        "text": f"maintidoc_test_text_{suffix}",
        "images": f"maintidoc_test_images_{suffix}",
    }

    report = {
        "timestamp_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "status": "FAIL",
        "production": PRODUCTION,
        "staging": staging,
        "expected_staging_version": expected_version,
        "test_aliases": test_aliases,
        "steps": [],
    }

    try:
        # Etape 1 : creation des deux alias
        # temporaires sur la version A.
        client.update_collection_aliases(
            change_aliases_operations=[
                create_operation(
                    test_aliases["text"],
                    PRODUCTION["text"],
                ),
                create_operation(
                    test_aliases["images"],
                    PRODUCTION["images"],
                ),
            ]
        )

        version = verify_pair(
            client,
            test_aliases,
            PRODUCTION,
        )

        assert version == "production_v1"

        report["steps"].append(
            "INITIAL_VERSION_A_PASS"
        )

        print("[PASS] Version A active")

        # Etape 2 : promotion des deux
        # alias ensemble vers la version B.
        version = switch_pair(
            client,
            test_aliases,
            staging,
        )

        assert version == expected_version

        report["steps"].append(
            "PROMOTION_VERSION_B_PASS"
        )

        print("[PASS] Promotion vers version B")

        # Etape 3 : rollback des deux
        # alias ensemble vers la version A.
        version = switch_pair(
            client,
            test_aliases,
            PRODUCTION,
        )

        assert version == "production_v1"

        report["steps"].append(
            "ROLLBACK_VERSION_A_PASS"
        )

        print("[PASS] Rollback vers version A")

        # Les alias reels ne doivent
        # avoir subi aucun changement.
        after = alias_map(client)

        for category in ("text", "images"):
            active = ACTIVE_ALIASES[category]

            assert (
                after.get(active)
                == original_aliases[active]
            )

        report["steps"].append(
            "ACTIVE_ALIASES_UNCHANGED_PASS"
        )

        print("[PASS] Alias reels inchanges")

        report["status"] = "PASS"

    finally:
        # Ne supprimer que les alias uniques
        # crees par CET essai.
        current = alias_map(client)

        cleanup = [
            delete_operation(name)
            for name in test_aliases.values()
            if name in current
        ]

        try:
            if cleanup:
                client.update_collection_aliases(
                    change_aliases_operations=cleanup
                )

            remaining = alias_map(client)

            if any(
                name in remaining
                for name in test_aliases.values()
            ):
                raise RuntimeError(
                    "Alias de test encore present."
                )

            report["cleanup"] = "PASS"

        except Exception as error:
            report["cleanup"] = str(error)
            report["status"] = "FAIL"

        REPORT_FILE.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        REPORT_FILE.write_text(
            json.dumps(
                report,
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    if report["status"] != "PASS":
        raise RuntimeError(
            "Promotion ou nettoyage non valide."
        )

    print("\nPROMOTION COORDONNEE : PASS")
    print("ROLLBACK COORDONNE : PASS")
    print("NETTOYAGE : PASS")
    print("Rapport :", REPORT_FILE)


if __name__ == "__main__":
    main()
