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

from PySide6.QtWidgets import QApplication

from converter.devanagari_ipa import PronunciationStore
from ui.ipa_converter_dialog import IPAReviewPanel
from ui.ipa_trial_page import IPATrialPage


class IPAReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_preview_edit_and_export(self):
        from test_eaf_alignment import EAF

        from converter.eaf_alignment import existing_tier_text

        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "source.eaf"
            output = Path(folder) / "result.eaf"
            original = EAF.replace("नमस्ते", "पानी").replace("आप कैसे हैं", "किताब")
            source.write_text(original, encoding="utf-8")
            page = IPATrialPage()
            with patch(
                "ui.ipa_trial_page.QFileDialog.getOpenFileName", return_value=(str(source), "")
            ):
                page._load()
            self.assertFalse(page.result_card.isHidden())
            self.assertTrue(page.save.isEnabled())
            page.edit.click()
            page.review.table.item(0, 4).setText("paːni")
            page.review.accept_button.click()
            self.assertFalse(page.result_card.isHidden())
            self.assertEqual(page.output.toPlainText(), "paːni\nkɪt̪aːb")
            for target in (source, output):
                with patch(
                    "ui.ipa_trial_page.QFileDialog.getSaveFileName", return_value=(str(target), "")
                ):
                    page._save()
            self.assertEqual(source.read_text(encoding="utf-8"), original)
            self.assertEqual(existing_tier_text(output, "IPA"), "paːni kɪt̪aːb")

    def test_copy_predictions_without_review_labels(self):
        page = IPATrialPage()
        page.source.setPlainText("अक्क थियो राज़ो")
        page.generate.click()
        page.copy.click()
        self.assertEqual(self.app.clipboard().text(), "əkk t̪ʰɪjoː ɾaːzoː")
        page.edit.click()
        page.review.table.item(0, 4).setText("əkkə")
        page.review.accept_button.click()
        page.copy.click()
        self.assertEqual(self.app.clipboard().text(), "əkkə t̪ʰɪjoː ɾaːzoː")

    def test_gap_tooltips_follow_source_blocks_and_corrections(self):
        page = IPATrialPage()
        page.review = IPAReviewPanel(["पानी 123", "किताब 456"])
        page._preview()
        doc = page.output.document()
        first = doc.find("…")
        second = doc.find("…", first)
        self.assertIn("123", first.charFormat().toolTip())
        self.assertIn("Block 1 · Word No. 2", first.charFormat().toolTip())
        self.assertIn("456", second.charFormat().toolTip())
        self.assertIn("Block 2 · Word No. 4", second.charFormat().toolTip())
        page.review.table.item(1, 4).setText("aː")
        page._preview()
        self.assertIn("456", doc.find("…").charFormat().toolTip())
        self.assertEqual(page.output.toPlainText().count("…"), 1)
        self.assertFalse(doc.find("aː").charFormat().toolTip())

    def test_mouse_hover_and_source_expansion(self):
        from PySide6.QtCore import QEvent, QPoint, Qt
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtTest import QTest

        page = IPATrialPage()
        page.resize(900, 720)
        page.source.setPlainText("पानी 123")
        page.generate.click()
        page.show()
        self.addCleanup(page.close)
        QTest.qWait(80)
        preview = page.output

        def move(point):
            event = QMouseEvent(
                QEvent.Type.MouseMove,
                point.toPointF(),
                preview.viewport().mapToGlobal(point).toPointF(),
                Qt.MouseButton.NoButton,
                Qt.MouseButton.NoButton,
                Qt.KeyboardModifier.NoModifier,
            )
            QApplication.sendEvent(preview.viewport(), event)

        marker = preview.document().find("…")
        right = preview.cursorRect(marker).center()
        marker.setPosition(marker.selectionStart())
        left = preview.cursorRect(marker).center()
        for point in (left + QPoint(2, 0), right - QPoint(2, 0)):
            move(point)
            QTest.qWait(30)
            self.assertTrue(preview.hint.isVisible())
            self.assertIn("123", preview.hint.text())
            self.assertIn("Block 1 · Word No. 2", preview.hint.text())
        move(QPoint(4, 60))
        QTest.qWait(30)
        self.assertFalse(preview.hint.isVisible())
        self.assertTrue(page.load.isVisible())
        self.assertFalse(page.source.isVisible())
        page.toggle.click()
        self.assertTrue(page.source.isVisible())
        self.assertTrue(preview.isVisible())
        page.source.setPlainText("किताब")
        self.assertFalse(preview.isVisible())
        self.assertIsNone(page.blocks)

    def test_missing_ipa_blocks_export_until_filled(self):
        page = IPATrialPage()
        page.source.setPlainText("पानी 123")
        page.generate.click()
        self.assertFalse(page.save.isEnabled())
        page.copy.click()
        self.assertEqual(self.app.clipboard().text(), page.output.toPlainText())
        self.assertEqual(self.app.clipboard().text(), "paːniː …")
        page.edit.click()
        page.review.table.item(1, 4).setText("test")
        page.review.accept_button.click()
        self.assertTrue(page.save.isEnabled())

    def test_review_keeps_source_blocks_after_inline_edit(self):
        with tempfile.TemporaryDirectory() as folder:
            store = PronunciationStore(Path(folder) / "dictionary.json")
            with patch("ui.ipa_converter_dialog.PronunciationStore", return_value=store):
                dialog = IPAReviewPanel(["पानी।", "किताब"], intervals=[(0, 1000), (1000, 2000)])
            self.assertEqual(dialog.table.rowCount(), 2)
            self.assertEqual(dialog.table.columnCount(), 5)
            self.assertEqual(
                [dialog.table.item(1, i).text() for i in range(5)],
                ["2", "2", "किताब", "kɪt̪aːb", ""],
            )
            dialog.table.item(0, 4).setText("paːni")
            self.assertEqual(dialog.table.item(0, 3).text(), "paːniː")
            self.assertEqual(dialog.draft(), (["paːni।", "kɪt̪aːb"], 0))

    def test_flagged_words_require_manual_ipa(self):
        with tempfile.TemporaryDirectory() as folder:
            store = PronunciationStore(Path(folder) / "dictionary.json")
            with patch("ui.ipa_converter_dialog.PronunciationStore", return_value=store):
                dialog = IPAReviewPanel(["अज्ञात 123"])
            self.assertEqual(dialog.table.rowCount(), 2)
            self.assertEqual(dialog.table.item(0, 4).text(), "")
            self.assertTrue(dialog.table.item(0, 4).toolTip())
            self.assertEqual(dialog.draft()[1], 2)


if __name__ == "__main__":
    unittest.main()
