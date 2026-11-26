
import unittest

from rag.generate_answer_rerank import (
    normalize_answer_citations,
    validate_citations,
)


class TestCitationNormalization(unittest.TestCase):

    def setUp(self):
        self.evidence = {
            "text_evidence": [
                {
                    "element_id": "P002-TEXT",
                    "page": 2,
                },
                {
                    "element_id": "P003-TABLE-1",
                    "page": 3,
                },
            ],
            "image_evidence": [],
        }

    def check_citations(self, citations):
        answer = {
            "answer": "Reponse pedagogique.",
            "citations": citations,
            "uncertainties": [],
            "needs_human_validation": False,
        }

        normalized = normalize_answer_citations(
            answer,
            self.evidence,
        )

        validation = validate_citations(
            normalized,
            self.evidence,
        )

        return normalized["citations"], validation

    def test_page_suffix_correct(self):
        citations, validation = self.check_citations(
            ["P002-TEXT:2", "P003-TABLE-1"]
        )

        self.assertEqual(
            citations,
            ["P002-TEXT", "P003-TABLE-1"],
        )
        self.assertTrue(validation["all_valid"])

    def test_wrong_page_rejected(self):
        citations, validation = self.check_citations(
            ["P002-TEXT:99"]
        )

        self.assertEqual(
            citations,
            ["P002-TEXT:99"],
        )
        self.assertFalse(validation["all_valid"])

    def test_unknown_reference_rejected(self):
        citations, validation = self.check_citations(
            ["P999-TEXT:2"]
        )

        self.assertFalse(validation["all_valid"])

    def test_valid_reference_preserved(self):
        citations, validation = self.check_citations(
            ["P003-TABLE-1"]
        )

        self.assertEqual(
            citations,
            ["P003-TABLE-1"],
        )
        self.assertTrue(validation["all_valid"])

    def test_duplicate_removed(self):
        citations, validation = self.check_citations(
            ["P002-TEXT:2", "P002-TEXT"]
        )

        self.assertEqual(
            citations,
            ["P002-TEXT"],
        )
        self.assertTrue(validation["all_valid"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
