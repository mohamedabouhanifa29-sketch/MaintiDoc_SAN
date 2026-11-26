import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "rag"))
from restore_bootstrap_qdrant import load_export


class TestPortableRestore(unittest.TestCase):
    def test_offline_export_integrity(self):
        data = load_export()
        self.assertEqual(len(data["maintidoc_text"]["points"]), 18)
        self.assertEqual(len(data["maintidoc_images"]["points"]), 6)
        self.assertEqual(data["maintidoc_text"]["dimension"], 1024)
        self.assertEqual(data["maintidoc_images"]["dimension"], 512)


if __name__ == "__main__":
    unittest.main()
