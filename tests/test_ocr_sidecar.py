"""OCR selectif: requetes non visuelles inchangees et provenance stricte."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "rag"))
from ocr_sidecar import figure_ocr_ids, get_targeted_ocr


class TestOCRSidecar(unittest.TestCase):
    def test_general_questions_do_not_select_ocr(self):
        for q in ("Que signifie AL-03 ?", "Supprime la LUN 001",
                  "Que faire en cas de volume indisponible ?",
                  "Quel est l'état SAN ?"):
            self.assertEqual(figure_ocr_ids(q), [])
            client = MagicMock()
            self.assertEqual(get_targeted_ocr(client, q), [])
            client.assert_not_called()
            client.scroll.assert_not_called()

    def test_explicit_figure_routes_to_correct_ocr(self):
        self.assertEqual(figure_ocr_ids("Explique FIG-02"), ["P003-IMAGE-1-OCR"])
        self.assertEqual(figure_ocr_ids("FIG-05 et fig 01"), [
            "P002-IMAGE-1-OCR", "P006-IMAGE-1-OCR"])
        self.assertEqual(figure_ocr_ids("FIG-99"), [])

    def test_stale_candidate_does_not_supply_evidence(self):
        with patch("ocr_sidecar.eligible_candidate", return_value=None):
            client = MagicMock()
            self.assertEqual(get_targeted_ocr(client, "FIG-02"), [])
            client.scroll.assert_not_called()

    def test_only_exact_verified_payload_returned(self):
        expected = {
            "element_id": "P003-IMAGE-1-OCR", "content": "verified",
            "type": "ocr_verified", "source": "manuel", "page": 3,
        }
        client = MagicMock()
        client.scroll.return_value = ([SimpleNamespace(payload=expected)], None)
        with patch("ocr_sidecar.eligible_candidate", return_value="ocr_stage"), patch(
            "stage_approved_ocr.prepare_entries", return_value=[expected]
        ):
            data = get_targeted_ocr(client, "Que montre FIG-02 ?")
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["element_id"], expected["element_id"])
        self.assertEqual(data[0]["retrieval_strategy"],
                         "verified_ocr_explicit_figure")
        client.scroll.assert_called_once()

    def test_mismatched_payload_fails_closed(self):
        expected = {"element_id": "P003-IMAGE-1-OCR", "type": "ocr_verified",
                    "content": "approuve"}
        client = MagicMock()
        client.scroll.return_value = ([
            SimpleNamespace(payload={"element_id": "P003-IMAGE-1-OCR",
                                     "type": "ocr_verified", "content": "modifie"})
        ], None)
        with patch("ocr_sidecar.eligible_candidate", return_value="ocr_stage"), patch(
            "stage_approved_ocr.prepare_entries", return_value=[expected]
        ):
            self.assertEqual(get_targeted_ocr(client, "FIG-02"), [])


if __name__ == "__main__":
    unittest.main()
