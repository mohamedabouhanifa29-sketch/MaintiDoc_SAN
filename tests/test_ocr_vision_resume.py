"""Tests de reprise OCR sans télécharger de modèle IA."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "rag"))
import ocr_vision_images as ocr


class TestOCRResume(unittest.TestCase):
    def test_only_pending_images_selected(self):
        images = {"A": {}, "B": {}, "C": {}}
        existing = {"A": {"element_id": "A"}}
        self.assertEqual(ocr.select_pending(images, existing, 5), ["B", "C"])
        self.assertEqual(ocr.select_pending(images, existing, 1), ["B"])
        self.assertEqual(ocr.select_pending(images, existing, 1, True), ["A"])

    def test_invalid_limit(self):
        with self.assertRaises(ValueError):
            ocr.run(0)

    def test_empty_pending_does_not_erase_report(self):
        with tempfile.TemporaryDirectory() as t:
            path = Path(t) / "ocr.json"
            contents = {"elements": [{"element_id": "P001", "transcription": "texte"}]}
            path.write_text(json.dumps(contents), encoding="utf-8")
            with patch.object(ocr, "OUTPUT", path), patch.object(
                ocr, "source_entries", return_value={"P001": {"source": {}}}
            ):
                self.assertEqual(ocr.run(6)["processed"], 0)
                self.assertEqual(json.loads(path.read_text()), contents)

    def test_incremental_write_preserves_existing(self):
        with tempfile.TemporaryDirectory() as t:
            path = Path(t) / "ocr.json"
            path.write_text(json.dumps({"elements": [
                {"element_id": "A", "transcription": "original"}]}), encoding="utf-8")
            images = {
                "A": {"source": {"source": "doc", "page": 1}, "path": Path(t) / "a.png"},
                "B": {"source": {"source": "doc", "page": 2}, "path": Path(t) / "b.png"},
            }
            fake = SimpleNamespace(message=SimpleNamespace(content="nouveau"))
            with patch.object(ocr, "OUTPUT", path), patch.object(
                ocr, "source_entries", return_value=images
            ), patch("ollama.chat", return_value=fake) as call:
                result = ocr.run(6)
            records = {e["element_id"]: e for e in
                       json.loads(path.read_text(encoding="utf-8"))["elements"]}
            self.assertEqual(result["processed"], 1)
            self.assertEqual(records["A"]["transcription"], "original")
            self.assertEqual(records["B"]["transcription"], "nouveau")
            self.assertFalse(records["B"]["verified_by_human"])
            self.assertEqual(call.call_count, 1)


if __name__ == "__main__":
    unittest.main()
