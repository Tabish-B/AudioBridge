"""Check timing-safe IPA tier generation for ELAN EAF files."""

import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

from converter.devanagari_ipa import predict_word
from converter.eaf_alignment import (
    add_reference_tier,
    align_ipa_to_blocks,
    existing_tier_text,
    read_timed_tiers,
    save_eaf,
    split_ipa_by_reference,
)

EAF = """<?xml version="1.0" encoding="UTF-8"?>
<ANNOTATION_DOCUMENT AUTHOR="" DATE="2026-12-12T10:00:00+05:30" FORMAT="3.0" VERSION="3.0">
  <HEADER MEDIA_FILE="" TIME_UNITS="milliseconds"/>
  <TIME_ORDER><TIME_SLOT TIME_SLOT_ID="ts1" TIME_VALUE="0"/><TIME_SLOT TIME_SLOT_ID="ts2" TIME_VALUE="1000"/><TIME_SLOT TIME_SLOT_ID="ts3" TIME_VALUE="1000"/><TIME_SLOT TIME_SLOT_ID="ts4" TIME_VALUE="2000"/></TIME_ORDER>
  <TIER TIER_ID="Devanagari Script" LINGUISTIC_TYPE_REF="default-lt">
    <ANNOTATION><ALIGNABLE_ANNOTATION ANNOTATION_ID="a1" TIME_SLOT_REF1="ts1" TIME_SLOT_REF2="ts2"><ANNOTATION_VALUE>नमस्ते</ANNOTATION_VALUE></ALIGNABLE_ANNOTATION></ANNOTATION>
    <ANNOTATION><ALIGNABLE_ANNOTATION ANNOTATION_ID="a2" TIME_SLOT_REF1="ts3" TIME_SLOT_REF2="ts4"><ANNOTATION_VALUE>आप कैसे हैं</ANNOTATION_VALUE></ALIGNABLE_ANNOTATION></ANNOTATION>
  </TIER>
  <LINGUISTIC_TYPE LINGUISTIC_TYPE_ID="default-lt" TIME_ALIGNABLE="true"/>
  <CONSTRAINT STEREOTYPE="Symbolic_Association" DESCRIPTION="1-1 association with a parent annotation"/>
  <LOCALE LANGUAGE_CODE="en"/>
</ANNOTATION_DOCUMENT>
"""


class EAFAlignmentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "sample.eaf"
        self.path.write_text(EAF, encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def test_distribution_keeps_every_token(self):
        _, _, tiers = read_timed_tiers(self.path)
        source = tiers[0]["annotations"]
        blocks = split_ipa_by_reference("nəməs.teː aːp kɛːsɛː hɛ̃ː", source)
        self.assertEqual(len(blocks), 2)
        self.assertEqual(" ".join(blocks).split(), "nəməs.teː aːp kɛːsɛː hɛ̃ː".split())
        self.assertEqual(blocks[0], "nəməs.teː")

    def test_extra_ipa_word_does_not_shift_later_blocks(self):
        source = [{"text": text} for text in ("पानी घर नाम", "भारत भाषा दिन", "रात किताब कमल")]
        expected = [
            " ".join(predict_word(word)[0] for word in row["text"].split()) for row in source
        ]
        ipa = expected[0] + " əɡztraː " + " ".join(expected[1:])
        blocks, review = align_ipa_to_blocks(ipa, source)
        self.assertEqual(blocks, [expected[0] + " əɡztraː", *expected[1:]])
        self.assertTrue({0, 1}.issubset(review))

    def test_dialect_boundary_repair_from_misplaced_tier_text(self):
        # Illustrative transcription of the boundary pattern shown in the report.
        source = [
            {"text": "पिछे"},
            {"text": "तैट्ठां फिरि आई ओऊं गाठे"},
            {"text": "ज़ह निचला थड़ा जैस जो स्कूल ऐ"},
        ]
        misplaced = [
            "pɪtʃʰeː taːiʈʈʰãː",
            "pʰiri aːiː oːũː ɡaːʈʰeː zəɦə",
            "nitʃəlaː t̪ʰəɾaː zɛːsə dʒoː skuːl ɛː",
        ]
        blocks, _ = align_ipa_to_blocks(" ".join(misplaced), source)
        self.assertEqual(blocks[0], "pɪtʃʰeː")
        self.assertEqual(blocks[1], "taːiʈʈʰãː pʰiri aːiː oːũː ɡaːʈʰeː")
        self.assertTrue(blocks[2].startswith("zəɦə nitʃəlaː"))

    def test_read_existing_symbolic_ipa_tier_for_repair(self):
        tree, root, tiers = read_timed_tiers(self.path)
        add_reference_tier(tree, root, tiers[0], ["nəməs.teː aːp", "kɛːsɛː hɛ̃ː"])
        output = self.path.with_name("misplaced.eaf")
        save_eaf(tree, output)
        self.assertEqual(existing_tier_text(output, "IPA"), "nəməs.teː aːp kɛːsɛː hɛ̃ː")
        with self.assertRaises(ValueError):
            existing_tier_text(output, "missing")

    def test_ascii_length_marks_and_dialect_boundary(self):
        source = [{"text": "तैट्ठां फिरि आई ओऊं गाठे"}, {"text": "ज़ह निचला"}]
        blocks, _ = align_ipa_to_blocks("ta:itʰã: pʰiri a:i: o:ũ: ga:tʰe: zəɦə nitʃəla:", source)
        self.assertEqual(blocks[0], "ta:itʰã: pʰiri a:i: o:ũ: ga:tʰe:")
        self.assertEqual(blocks[1], "zəɦə nitʃəla:")

    def test_long_transcript_keeps_local_boundaries(self):
        vocabulary = ("पानी", "घर", "नाम", "भारत", "भाषा", "दिन", "रात", "किताब", "कमल")
        source = [
            {"text": " ".join(vocabulary[(i + j * 2) % len(vocabulary)] for j in range(3))}
            for i in range(3400)
        ]
        expected = [
            " ".join(predict_word(word)[0] for word in row["text"].split()) for row in source
        ]
        parts = [text.split() for text in expected]
        for index in range(10, len(parts), 37):
            parts[index].insert(1, "əɡztraː")
        blocks, review = align_ipa_to_blocks(" ".join(" ".join(p) for p in parts), source)
        self.assertEqual(
            [" ".join(w for w in block.split() if w != "əɡztraː") for block in blocks], expected
        )
        self.assertTrue(review)

    def test_explicit_lines_are_exact_and_count_checked(self):
        source = [{"text": "पानी"}, {"text": "घर"}, {"text": "नाम"}]
        blocks, review = align_ipa_to_blocks("paːniː\nɡʱəɾ\n", source, "lines")
        self.assertEqual(blocks, ["paːniː", "ɡʱəɾ", ""])
        self.assertFalse(review)
        with self.assertRaisesRegex(ValueError, "Expected 3 lines"):
            align_ipa_to_blocks("paːniː", source, "lines")

    def test_review_is_invalidated_when_input_changes(self):
        from PySide6.QtWidgets import QApplication

        from ui.ipa_alignment_dialog import IPAAlignmentDialog

        app = QApplication.instance() or QApplication([])
        panel = IPAAlignmentDialog(self.path)
        panel.method.setCurrentIndex(1)
        panel.ipa_input.setPlainText("nəməs.teː\naːp kɛːsɛː hɛ̃ː")
        panel._preview()
        self.assertTrue(panel.save_button.isEnabled())
        self.assertEqual(panel.table.item(1, 2).text(), "aːp kɛːsɛː hɛ̃ː")
        panel.ipa_input.setPlainText("changed")
        self.assertFalse(panel.save_button.isEnabled())
        self.assertEqual(panel.table.rowCount(), 0)
        panel.deleteLater()
        app.processEvents()

    def test_reference_tier_preserves_source_timing_and_has_parent_links(self):
        tree, root, tiers = read_timed_tiers(self.path)
        source = tiers[0]
        output = add_reference_tier(tree, root, source, ["nəməs.teː", "aːp kɛːsɛː hɛ̃ː"])
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "output.eaf"
            save_eaf(output, target)
            _, out_root, out_tiers = read_timed_tiers(target)
            self.assertEqual(len(out_tiers[0]["annotations"]), 2)
            new_tier = next(t for t in out_root if t.tag == "TIER" and t.get("TIER_ID") == "IPA")
            self.assertEqual(new_tier.get("PARENT_REF"), "Devanagari Script")
            refs = [list(w)[0] for w in new_tier.findall("./ANNOTATION")]
            self.assertEqual([item.get("ANNOTATION_REF") for item in refs], ["a1", "a2"])
            self.assertEqual(
                [item.findtext("ANNOTATION_VALUE") for item in refs],
                ["nəməs.teː", "aːp kɛːsɛː hɛ̃ː"],
            )
            self.assertEqual([t["id"] for t in out_tiers], ["Devanagari Script"])

    def test_existing_tier_name_is_rejected_and_empty_block_can_be_reviewed(self):
        tree, root, tiers = read_timed_tiers(self.path)
        with self.assertRaisesRegex(ValueError, "already exists"):
            add_reference_tier(tree, root, tiers[0], ["one", "two"], "Devanagari Script")
        result = add_reference_tier(tree, root, tiers[0], ["", "two"])
        self.assertIsNotNone(result)

    def test_generated_tier_defaults_after_source_or_can_be_placed_at_end(self):
        for placement, expected in [
            ("after_source", ["Devanagari Script", "IPA", "Other"]),
            ("end", ["Devanagari Script", "Other", "IPA"]),
        ]:
            with self.subTest(placement=placement):
                tree, root, tiers = read_timed_tiers(self.path)
                ET.SubElement(root, "TIER", {"TIER_ID": "Other"})

                add_reference_tier(
                    tree,
                    root,
                    tiers[0],
                    ["nəməs.teː", "aːp kɛːsɛː hɛ̃ː"],
                    placement=placement,
                )

                actual = [tier.get("TIER_ID") for tier in root if tier.tag == "TIER"]
                self.assertEqual(actual, expected)


if __name__ == "__main__":
    unittest.main()
