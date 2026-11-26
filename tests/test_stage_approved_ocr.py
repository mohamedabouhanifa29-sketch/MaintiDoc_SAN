"""Safety tests for staging of human-reviewed OCR (no production alias writes)."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "rag"))
from stage_approved_ocr import prepare_entries, source_digest, build_candidate


class TestApprovedOCRStaging(unittest.TestCase):
    def test_reviewed_ocr_has_provenance_and_source(self):
        entries = prepare_entries()
        self.assertTrue(all(entry["type"] == "ocr_verified" for entry in entries))
        self.assertTrue(all(entry["image_sha256"] and entry["reviewed_by"]
                            for entry in entries))
        self.assertTrue(all(entry["element_id"].endswith("-OCR")
                            for entry in entries))

    def test_deterministic_digest(self):
        source = {"text": "collection_a", "images": "collection_b"}
        entries = [{"element_id": "P002-IMAGE-1-OCR"}]
        self.assertEqual(source_digest(entries, source),
                         source_digest(entries, source))
        self.assertNotEqual(source_digest(entries, source),
                            source_digest([], source))

    def test_existing_candidate_cannot_be_overwritten(self):
        client = Mock()
        client.collection_exists.return_value = True
        with self.assertRaisesRegex(RuntimeError, "already exists"):
            build_candidate(client, {}, [], {"text": "existing", "images": "existing2"})
        client.create_collection.assert_not_called()

    def test_failure_without_index_changes_if_review_invalid(self):
        with patch("stage_approved_ocr.approved_transcriptions", return_value=[]):
            self.assertEqual(prepare_entries(), [])


if __name__ == "__main__":
    unittest.main()
