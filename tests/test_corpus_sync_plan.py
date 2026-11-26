
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "rag"))

from plan_corpus_sync import build_sync_plan


class TestCorpusSyncPlan(unittest.TestCase):

    def test_no_changes(self):
        data = {
            "sources": {
                "manuel.pdf": {
                    "sha256": "abc",
                }
            },
            "elements": {
                "manuel.pdf::text::P001-TEXT": {
                    "element_id": "P001-TEXT",
                    "type": "text",
                    "source": "manuel.pdf",
                    "page": 1,
                    "content_sha256": "123",
                }
            },
        }

        result = build_sync_plan(data, data)

        self.assertEqual(
            result["status"], "NO_CHANGES"
        )
        self.assertEqual(
            len(result["operations"]), 0
        )

    def test_changed_content(self):
        old = {
            "sources": {},
            "elements": {
                "doc.pdf::text::P001-TEXT": {
                    "element_id": "P001-TEXT",
                    "type": "text",
                    "source": "doc.pdf",
                    "page": 1,
                    "content_sha256": "old",
                }
            },
        }

        new = {
            "sources": {},
            "elements": {
                "doc.pdf::text::P001-TEXT": {
                    "element_id": "P001-TEXT",
                    "type": "text",
                    "source": "doc.pdf",
                    "page": 1,
                    "content_sha256": "new",
                }
            },
        }

        result = build_sync_plan(old, new)

        self.assertEqual(
            result["summary"]["update"], 1
        )
        self.assertEqual(
            result["operations"][0]["action"],
            "UPDATE",
        )

    def test_changed_pdf_without_reextraction(self):
        old = {
            "sources": {
                "doc.pdf": {"sha256": "old"},
            },
            "elements": {},
        }

        new = {
            "sources": {
                "doc.pdf": {"sha256": "new"},
            },
            "elements": {},
        }

        result = build_sync_plan(old, new)

        self.assertEqual(
            result["status"],
            "BLOCKED_REEXTRACTION_REQUIRED",
        )


if __name__ == "__main__":
    unittest.main()


class TestCorpusSyncPlanExtra(unittest.TestCase):

    @staticmethod
    def manifest(elements):
        return {"sources": {}, "elements": elements}

    @staticmethod
    def element(element_id, kind, page, content_hash):
        return {
            "element_id": element_id,
            "type": kind,
            "source": "doc.pdf",
            "page": page,
            "content_sha256": content_hash,
        }

    def test_add_new_element(self):
        key = "doc.pdf::text::P002-TEXT"

        old = self.manifest({})
        new = self.manifest({
            key: self.element("P002-TEXT", "text", 2, "abc123")
        })

        result = build_sync_plan(old, new)

        self.assertEqual(result["status"], "CHANGES_DETECTED")
        self.assertEqual(result["summary"]["add"], 1)
        self.assertTrue(result["operations"][0]["requires_embedding"])

    def test_remove_element_requires_confirmation(self):
        key = "doc.pdf::text::P002-TEXT"

        old = self.manifest({
            key: self.element("P002-TEXT", "text", 2, "abc123")
        })
        new = self.manifest({})

        result = build_sync_plan(old, new)

        self.assertEqual(result["summary"]["delete"], 1)
        self.assertEqual(result["operations"][0]["action"], "DELETE")
        self.assertTrue(
            result["operations"][0]["requires_human_confirmation"]
        )
        self.assertFalse(
            result["operations"][0]["requires_embedding"]
        )

    def test_mixed_changes(self):
        old = self.manifest({
            "doc.pdf::text::P001-TEXT":
                self.element("P001-TEXT", "text", 1, "old"),
            "doc.pdf::image::P002-IMAGE-1":
                self.element("P002-IMAGE-1", "image", 2, "image_old"),
        })

        new = self.manifest({
            "doc.pdf::text::P001-TEXT":
                self.element("P001-TEXT", "text", 1, "new"),
            "doc.pdf::table::P003-TABLE-1":
                self.element("P003-TABLE-1", "table", 3, "table_new"),
        })

        result = build_sync_plan(old, new)

        self.assertEqual(
            result["summary"],
            {"add": 1, "update": 1, "delete": 1},
        )
        self.assertEqual(len(result["operations"]), 3)

