"""Unit tests for read-only OCR retrieval checks."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "rag"))
from evaluate_ocr_retrieval import find_rank


class TestOCRSpecificRetrieval(unittest.TestCase):
    def test_found_at_expected_rank(self):
        points = [
            SimpleNamespace(payload={"element_id": "P002-TEXT"}),
            SimpleNamespace(payload={"element_id": "P002-IMAGE-1-OCR"}),
        ]
        self.assertEqual(find_rank(points, "P002-IMAGE-1-OCR"), 2)

    def test_missing_target(self):
        self.assertIsNone(find_rank([SimpleNamespace(payload={})], "P002-IMAGE-1-OCR"))

    def test_empty_results(self):
        self.assertIsNone(find_rank([], "P002-IMAGE-1-OCR"))


if __name__ == "__main__":
    unittest.main()
