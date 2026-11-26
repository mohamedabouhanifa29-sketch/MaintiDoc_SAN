import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "rag"))

from qdrant_version_pin import get_version, pin_collections


class FakeQdrant:
    def __init__(self, mapping, collections):
        self.mapping = mapping
        self.collections = set(collections)

    def get_aliases(self):
        aliases = [
            SimpleNamespace(
                alias_name=name,
                collection_name=target,
            )
            for name, target in self.mapping.items()
        ]
        return SimpleNamespace(aliases=aliases)

    def collection_exists(self, name):
        return name in self.collections


class TestQdrantVersionPin(unittest.TestCase):

    def test_production_pair(self):
        self.assertEqual(
            get_version(
                "maintidoc_text",
                "maintidoc_images"
            ),
            "production_v1"
        )

    def test_staging_pair(self):
        self.assertEqual(
            get_version(
                "maintidoc_stage_text_9f557a74d1e9",
                "maintidoc_stage_images_9f557a74d1e9"
            ),
            "staging_9f557a74d1e9"
        )

    def test_mixed_pair_rejected(self):
        with self.assertRaises(RuntimeError):
            get_version(
                "maintidoc_text",
                "maintidoc_stage_images_9f557a74d1e9"
            )

    def test_different_staging_versions_rejected(self):
        with self.assertRaises(RuntimeError):
            get_version(
                "maintidoc_stage_text_aaaaaaaaaaaa",
                "maintidoc_stage_images_bbbbbbbbbbbb"
            )

    def test_missing_alias_rejected(self):
        client = FakeQdrant(
            {"maintidoc_active_text": "maintidoc_text"},
            ["maintidoc_text"]
        )
        with self.assertRaises(RuntimeError):
            pin_collections(client)

    def test_missing_collection_rejected(self):
        client = FakeQdrant(
            {
                "maintidoc_active_text": "maintidoc_text",
                "maintidoc_active_images": "maintidoc_images",
            },
            ["maintidoc_text"]
        )
        with self.assertRaises(RuntimeError):
            pin_collections(client)

    def test_pin_remains_stable_after_alias_change(self):
        client = FakeQdrant(
            {
                "maintidoc_active_text": "maintidoc_text",
                "maintidoc_active_images": "maintidoc_images",
            },
            [
                "maintidoc_text",
                "maintidoc_images",
                "maintidoc_stage_text_9f557a74d1e9",
                "maintidoc_stage_images_9f557a74d1e9",
            ]
        )

        pinned = pin_collections(client)

        client.mapping["maintidoc_active_text"] = (
            "maintidoc_stage_text_9f557a74d1e9"
        )
        client.mapping["maintidoc_active_images"] = (
            "maintidoc_stage_images_9f557a74d1e9"
        )

        self.assertEqual(
            pinned["text"],
            "maintidoc_text"
        )
        self.assertEqual(
            pinned["images"],
            "maintidoc_images"
        )

        next_pinned = pin_collections(client)
        self.assertEqual(
            next_pinned["version"],
            "staging_9f557a74d1e9"
        )


if __name__ == "__main__":
    unittest.main()
