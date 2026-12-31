"""Exercise the embedded research pages and their outputs."""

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
from converter.eaf_statistics import scan_folder
from ui.elan_statistics_page import ELANStatisticsPage
from ui.ipa_trial_page import IPATrialPage

EAF = """<ANNOTATION_DOCUMENT>
<HEADER TIME_UNITS="milliseconds"/><TIME_ORDER>
<TIME_SLOT TIME_SLOT_ID="t1" TIME_VALUE="0"/>
<TIME_SLOT TIME_SLOT_ID="t2" TIME_VALUE="1200"/></TIME_ORDER>
<TIER TIER_ID="Orthographic"><ANNOTATION>
<ALIGNABLE_ANNOTATION ANNOTATION_ID="a1" TIME_SLOT_REF1="t1" TIME_SLOT_REF2="t2">
<ANNOTATION_VALUE>पानी</ANNOTATION_VALUE></ALIGNABLE_ANNOTATION></ANNOTATION></TIER>
<LINGUISTIC_TYPE LINGUISTIC_TYPE_ID="default" TIME_ALIGNABLE="true"/>
</ANNOTATION_DOCUMENT>"""


class ResearchPagesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_trial_reviews_and_exports_eaf_without_modal_review(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source.eaf"
            source.write_text(EAF, encoding="utf-8")
            page = IPATrialPage()
            with (
                patch(
                    "ui.ipa_trial_page.QFileDialog.getOpenFileName", return_value=(str(source), "")
                ),
                patch(
                    "ui.ipa_converter_dialog.PronunciationStore",
                    return_value=PronunciationStore(root / "dictionary.json"),
                ),
            ):
                page._load()
            self.assertFalse(page.result_card.isHidden())
            page.edit.click()
            self.assertIs(page.stack.currentWidget(), page.review)
            page.review._finish()
            self.assertEqual(page.blocks, ["paːniː"])
            output = root / "out.eaf"
            with patch(
                "ui.ipa_trial_page.QFileDialog.getSaveFileName", return_value=(str(output), "")
            ):
                page._save()
            self.assertTrue(output.exists())
            self.assertIn("REF_ANNOTATION", output.read_text(encoding="utf-8"))
            self.assertEqual(source.read_text(encoding="utf-8"), EAF)

    def test_statistics_assigns_tiers_and_calculates(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "source.eaf").write_text(EAF, encoding="utf-8")
            page = ELANStatisticsPage()
            page._scanned(scan_folder(folder), None)
            page._calculate()
            self.assertEqual(page.totals["Orthographic"]["coverage_ms"], 1200)
            self.assertTrue(page.export.isEnabled())
            page.mapping.cellWidget(0, 1).setCurrentText("IPA")
            self.assertFalse(page.export.isEnabled())


if __name__ == "__main__":
    unittest.main()
