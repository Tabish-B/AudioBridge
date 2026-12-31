"""Check lossless tier placement and native SPT document exports."""

import os
import sys
import tempfile
import unittest
import uuid
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

if sys.platform == "darwin":
    os.environ.setdefault("QT_MEDIA_BACKEND", "darwin")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from converter.spt import (
    DEFAULT_CREDITS,
    document_sections,
    export_sample,
    read_tiers,
    transcription,
)
from ui.spt_page import SPTPage, suggested_tiers

EAF = """<ANNOTATION_DOCUMENT>
<HEADER TIME_UNITS="milliseconds"/><TIME_ORDER>
<TIME_SLOT TIME_SLOT_ID="t1" TIME_VALUE="0"/><TIME_SLOT TIME_SLOT_ID="t2" TIME_VALUE="1000"/>
<TIME_SLOT TIME_SLOT_ID="t3" TIME_VALUE="2000"/><TIME_SLOT TIME_SLOT_ID="t4" TIME_VALUE="3000"/>
</TIME_ORDER>
<TIER TIER_ID="Devanagari Script"><ANNOTATION>
<ALIGNABLE_ANNOTATION ANNOTATION_ID="a1" TIME_SLOT_REF1="t1" TIME_SLOT_REF2="t2">
<ANNOTATION_VALUE>पानी</ANNOTATION_VALUE></ALIGNABLE_ANNOTATION></ANNOTATION></TIER>
<TIER TIER_ID="IPA"><ANNOTATION><REF_ANNOTATION ANNOTATION_ID="a2" ANNOTATION_REF="a1">
<ANNOTATION_VALUE>paːniː</ANNOTATION_VALUE></REF_ANNOTATION></ANNOTATION></TIER>
<TIER TIER_ID="Dialect Specific"><ANNOTATION>
<ALIGNABLE_ANNOTATION ANNOTATION_ID="a3" TIME_SLOT_REF1="t3" TIME_SLOT_REF2="t4">
<ANNOTATION_VALUE>पाणी - dialect note</ANNOTATION_VALUE></ALIGNABLE_ANNOTATION></ANNOTATION></TIER>
</ANNOTATION_DOCUMENT>"""
TIERS = ["Devanagari Script", "IPA", "Dialect Specific"]


class SPTTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "sample.eaf"
        self.source.write_text(EAF, encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def test_continuous_sections_and_sparse_dialect(self):
        data = transcription(read_tiers(self.source), TIERS, sentence_marks=False)
        self.assertEqual(
            "".join(text for text, _ in data["standard"]), "पानी [पाणी - dialect note]"
        )
        self.assertEqual(data["ipa"], [("paːniː", "ipa")])
        self.assertEqual(
            [s[0] for s in document_sections(read_tiers(self.source), TIERS)],
            ["Standard Devanagari", "IPA"],
        )
        with self.assertRaises(ValueError):
            transcription(read_tiers(self.source), ["IPA", "IPA", "Dialect Specific"])

    def test_dialogue_preserves_turn_order_and_columns(self):
        def block(start, text):
            return {"start": start, "end": start + 100, "text": text}

        tiers = {
            "s1": [block(0, "पहला"), block(400, "फिर")],
            "i1": [block(0, "pəɦlaː"), block(400, "pʰɪr")],
            "s2": [block(200, "दूसरा"), block(600, "अंत")],
            "i2": [block(200, "duːsraː"), block(600, "ənt")],
            "d1": [block(0, "स्थानीय")],
        }
        sections = document_sections(tiers, [["s1", "i1", "d1"], ["s2", "i2", None]], False)
        self.assertEqual([section[0] for section in sections], ["Standard Devanagari", "IPA"])
        rows = sections[0][1]
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0][0][-1], (" [स्थानीय]", "dialect"))
        self.assertEqual(rows[0][1], [("दूसरा", "standard")])
        self.assertEqual(rows[1][0], [("फिर", "standard")])
        self.assertEqual(sections[1][1][1][1], [("ənt", "ipa")])
        with self.assertRaises(ValueError):
            document_sections(tiers, [["s1", "i1", None], ["s2", "i1", None]])

    def test_suggests_explicit_speaker_tiers(self):
        names = ["Devanagari P1", "IPA P1", "Dialect P1", "Devanagari P2", "IPA P2"]
        self.assertEqual(
            suggested_tiers(names, {}),
            [["Devanagari P1", "IPA P1", "Dialect P1"], ["Devanagari P2", "IPA P2", None]],
        )
        self.assertIsNone(suggested_tiers(TIERS, {}))

    def test_tier_controls_remain_available_in_each_layout(self):
        page = SPTPage()
        page._load([self.source])
        for mode in (0, 1, 2):
            page.mode.setCurrentIndex(mode)
            self.assertFalse(page.speaker_groups[0].isHidden())
            self.assertEqual(page.speaker_groups[1].isHidden(), mode != 1)
            self.assertEqual(page.label_hint.isHidden(), mode != 2)
        page.deleteLater()

    def test_labeled_dialogue_preserves_order_and_rejects_unlabeled_text(self):
        def block(text):
            return {"start": 0, "end": 1000, "text": text}

        tiers = {
            "s": [block("P2: नमस्ते P1: प्रणाम")],
            "i": [block("P2: nəmasteː P1: prəɳaːm")],
        }
        sections = document_sections(tiers, {"labeled": ["s", "i", None]}, False)
        self.assertEqual(sections[0][1][0][0], [])
        self.assertEqual(sections[0][1][0][1], [("नमस्ते", "standard")])
        self.assertEqual(sections[0][1][1][0], [("प्रणाम", "standard")])
        with self.assertRaisesRegex(ValueError, "Unlabeled dialogue"):
            document_sections({**tiers, "i": [block("nəmasteː")]}, {"labeled": ["s", "i", None]})

    def test_dialect_word_is_bracketed_without_replacing_source(self):
        tiers = {
            "s": [{"start": 0, "end": 1000, "text": "चिन्तू आया"}],
            "i": [{"start": 0, "end": 1000, "text": "tʃɪntuː"}],
            "d": [{"start": 0, "end": 1000, "text": "च़िन्तू - place"}],
        }
        runs = transcription(tiers, ["s", "i", "d"])["standard"]
        self.assertEqual("".join(text for text, _ in runs), "चिन्तू [च़िन्तू - place] आया ।")
        self.assertEqual(
            "".join(text for text, _ in transcription(tiers, ["s", "i", "d"], False)["standard"]),
            "चिन्तू [च़िन्तू - place] आया",
        )

    def test_ambiguous_words_and_existing_punctuation_are_preserved(self):
        tiers = {
            "s": [{"start": 0, "end": 1000, "text": "चलते चलते।"}],
            "i": [{"start": 0, "end": 1000, "text": "tʃəlt̪eː"}],
            "d": [{"start": 0, "end": 1000, "text": "च़लते"}],
        }
        runs = transcription(tiers, ["s", "i", "d"])["standard"]
        self.assertEqual("".join(text for text, _ in runs), "चलते चलते। [च़लते]")

    def test_ipa_group_marks_are_optional_and_not_duplicated(self):
        tiers = read_tiers(self.source)
        self.assertEqual(transcription(tiers, TIERS, ipa_marks=True)["ipa"], [("paːniː |", "ipa")])
        tiers["IPA"][0]["text"] = "paːniː ‖"
        self.assertEqual(transcription(tiers, TIERS, ipa_marks=True)["ipa"], [("paːniː ‖", "ipa")])
        tiers["IPA"][0]["text"] = "paːniː"
        tiers["Devanagari Script"][0]["text"] = "पानी।"
        self.assertEqual(transcription(tiers, TIERS, ipa_marks=True)["ipa"], [("paːniː ‖", "ipa")])

    def test_optional_editorial_marks_and_watermark_can_be_disabled(self):
        (output,) = export_sample(
            self.source,
            self.root / "plain",
            TIERS,
            formats=("docx",),
            sentence_marks=False,
            watermark=False,
        )
        with zipfile.ZipFile(output) as archive:
            text = "".join(ET.fromstring(archive.read("word/document.xml")).itertext())
            self.assertNotIn("।", text)
            self.assertNotIn("word/header1.xml", archive.namelist())

    def test_docx_and_pdf_keep_source_and_do_not_overwrite(self):
        outputs = export_sample(self.source, self.root / "out", TIERS)
        self.assertEqual([p.name for p in outputs], ["sample.docx", "sample.pdf"])
        self.assertTrue(outputs[1].read_bytes().startswith(b"%PDF"))
        with zipfile.ZipFile(outputs[0]) as archive:
            document = ET.fromstring(archive.read("word/document.xml"))
            text = "".join(document.itertext())
            for expected in ("पानी", "paːniː", "पाणी - dialect note", DEFAULT_CREDITS["pi"]):
                self.assertIn(expected, text)
            self.assertLess(text.index("पानी"), text.index("paːniː"))
            self.assertNotIn("00:00:", text)
            fonts = ET.fromstring(archive.read("word/fontTable.xml"))
            namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
            embedded = fonts.findall(f".//{namespace}embedRegular")
            self.assertEqual(len(embedded), 2)
            for index, element in enumerate(embedded, 1):
                key = uuid.UUID(element.get(namespace + "fontKey").strip("{}"))
                data = archive.read(f"word/fonts/spt-{index}.odttf")
                self.assertEqual(
                    bytes(a ^ b for a, b in zip(data[:4], key.bytes[::-1])), b"\x00\x01\x00\x00"
                )
        with self.assertRaises(FileExistsError):
            export_sample(self.source, self.root / "out", TIERS)
        self.assertEqual(self.source.read_text(encoding="utf-8"), EAF)


if __name__ == "__main__":
    unittest.main()
