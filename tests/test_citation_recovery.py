
import unittest

from agents.workflow import citation_validation_node


class TestCitationRecovery(unittest.TestCase):

    def make_state(
        self,
        answer,
        citations,
    ):
        return {
            "answer_data": {
                "response": {
                    "answer": answer,
                    "citations": citations,
                    "uncertainties": [],
                    "needs_human_validation": False,
                }
            },
            "reranked_evidence": {
                "text_evidence": [
                    {"element_id": "P002-TEXT"},
                    {"element_id": "P003-TABLE-1"},
                ],
                "image_evidence": [],
            },
            "mcp_result": {
                "used": False,
                "tool": None,
                "data": None,
            },
        }

    def test_recover_from_inline_references(self):
        state = self.make_state(
            (
                "Une LUN est un volume logique "
                "[P002-TEXT]. Le LUN masking "
                "controle son acces "
                "[P003-TABLE-1]."
            ),
            [
                "Extrait complet de la page 2",
                "Texte complet du tableau page 3",
            ],
        )

        result = citation_validation_node(
            state
        )["result"]

        self.assertEqual(
            result["citations"],
            ["P002-TEXT", "P003-TABLE-1"],
        )
        self.assertTrue(
            result["citation_validation"]["all_valid"]
        )

    def test_reject_unknown_reference(self):
        state = self.make_state(
            "Une LUN est un volume [P999-TEXT].",
            ["Texte complet du document"],
        )

        result = citation_validation_node(
            state
        )["result"]

        self.assertFalse(
            result["citation_validation"]["all_valid"]
        )

        self.assertTrue(
            result["needs_human_validation"]
        )

    def test_preserve_valid_citations(self):
        state = self.make_state(
            "Une LUN est un volume [P002-TEXT].",
            ["P002-TEXT"],
        )

        result = citation_validation_node(
            state
        )["result"]

        self.assertEqual(
            result["citations"],
            ["P002-TEXT"],
        )
        self.assertTrue(
            result["citation_validation"]["all_valid"]
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
