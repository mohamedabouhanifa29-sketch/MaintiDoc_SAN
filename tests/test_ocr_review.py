import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from agents import ocr_review


class TestOCRReview(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = patch.object(
            ocr_review, "REVIEWS", Path(self.tmp.name) / "review.json"
        )
        p.start()
        self.addCleanup(p.stop)

    def test_unreadable_cannot_be_approved(self):
        element_id = next(iter(ocr_review.source_entries()))
        with self.assertRaises(ValueError):
            ocr_review.submit_review(
                element_id, "approved", "ILLISIBLE", "supervisor_1", "supervisor"
            )

    def test_non_supervisor_cannot_submit(self):
        element_id = next(iter(ocr_review.source_entries()))
        with self.assertRaises(PermissionError):
            ocr_review.submit_review(
                element_id, "approved", "texte", "technician", "technician"
            )

    def test_reviewer_approval_and_image_provenance(self):
        element_id = next(iter(ocr_review.source_entries()))
        event = ocr_review.submit_review(
            element_id, "approved", "Texte controle par le relecteur.",
            "supervisor_1", "supervisor"
        )
        self.assertEqual(event["decision"], "approved")
        self.assertEqual(len(ocr_review.approved_transcriptions()), 1)
        ocr_review.submit_review(
            element_id, "unreadable", "", "supervisor_1", "supervisor"
        )
        self.assertFalse(ocr_review.approved_transcriptions())

    def test_fake_element_refused(self):
        with self.assertRaises(ValueError):
            ocr_review.submit_review(
                "P999-IMAGE-1", "approved", "Texte", "supervisor_1", "supervisor"
            )


if __name__ == "__main__":
    unittest.main()
