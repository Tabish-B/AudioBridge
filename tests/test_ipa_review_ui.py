"""Exercise the IPA review dialog without opening a desktop window."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

if sys.platform == "darwin":
    os.environ.setdefault("QT_MEDIA_BACKEND", "darwin")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from converter.devanagari_ipa import PronunciationStore
from ui.ipa_converter_dialog import IPAReviewPanel


class IPAReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_review_keeps_source_blocks_and_resets_edited_confirmation(self):
        with tempfile.TemporaryDirectory() as folder:
            store = PronunciationStore(Path(folder) / "dictionary.json")
            with patch("ui.ipa_converter_dialog.PronunciationStore", return_value=store):
                dialog = IPAReviewPanel(["पानी।", "किताब"], intervals=[(0, 1000), (1000, 2000)])
            self.assertEqual(dialog.table.rowCount(), 2)
            dialog._finish()
            self.assertIsNone(dialog.output_blocks)
            for row in range(2):
                dialog.table.item(row, 4).setCheckState(Qt.CheckState.Checked)
            dialog.table.item(0, 2).setText("paːni")
            self.assertEqual(dialog.table.item(0, 4).checkState(), Qt.CheckState.Unchecked)
            dialog.table.item(0, 4).setCheckState(Qt.CheckState.Checked)
            dialog._finish()
            self.assertEqual(dialog.output_blocks, ["paːni।", "kɪt̪aːb"])

    def test_flagged_words_require_manual_ipa(self):
        with tempfile.TemporaryDirectory() as folder:
            store = PronunciationStore(Path(folder) / "dictionary.json")
            with patch("ui.ipa_converter_dialog.PronunciationStore", return_value=store):
                dialog = IPAReviewPanel(["अज्ञात 123"])
            self.assertEqual(dialog.table.rowCount(), 2)
            self.assertEqual(dialog.table.item(0, 2).text(), "")
            self.assertTrue(dialog.table.item(0, 5).text())
            self.assertEqual(dialog.table.item(1, 3).text(), "Needs review")
            dialog.table.item(0, 4).setCheckState(Qt.CheckState.Checked)
            dialog._finish()
            self.assertIsNone(dialog.output_blocks)


if __name__ == "__main__":
    unittest.main()
