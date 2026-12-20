"""Check coverage, reference timing and folder aggregation."""

import tempfile
import unittest
from pathlib import Path

from converter.eaf_statistics import read_eaf, scan_folder, summarize, union_duration

EAF = """<ANNOTATION_DOCUMENT>
<HEADER TIME_UNITS="milliseconds"/>
<TIME_ORDER>
<TIME_SLOT TIME_SLOT_ID="t1" TIME_VALUE="0"/>
<TIME_SLOT TIME_SLOT_ID="t2" TIME_VALUE="1000"/>
<TIME_SLOT TIME_SLOT_ID="t3" TIME_VALUE="500"/>
<TIME_SLOT TIME_SLOT_ID="t4" TIME_VALUE="1500"/>
</TIME_ORDER>
<TIER TIER_ID="Orthographic">
<ANNOTATION><ALIGNABLE_ANNOTATION ANNOTATION_ID="a1" TIME_SLOT_REF1="t1" TIME_SLOT_REF2="t2"><ANNOTATION_VALUE>पानी</ANNOTATION_VALUE></ALIGNABLE_ANNOTATION></ANNOTATION>
<ANNOTATION><ALIGNABLE_ANNOTATION ANNOTATION_ID="a2" TIME_SLOT_REF1="t3" TIME_SLOT_REF2="t4"><ANNOTATION_VALUE>घर</ANNOTATION_VALUE></ALIGNABLE_ANNOTATION></ANNOTATION>
</TIER>
<TIER TIER_ID="IPA"><ANNOTATION><REF_ANNOTATION ANNOTATION_ID="a3" ANNOTATION_REF="a1"><ANNOTATION_VALUE>paːniː</ANNOTATION_VALUE></REF_ANNOTATION></ANNOTATION></TIER>
<TIER TIER_ID="Nonstandard"><ANNOTATION><REF_ANNOTATION ANNOTATION_ID="a4" ANNOTATION_REF="a3"><ANNOTATION_VALUE>पानी</ANNOTATION_VALUE></REF_ANNOTATION></ANNOTATION></TIER>
</ANNOTATION_DOCUMENT>"""


class EAFStatisticsTests(unittest.TestCase):
    def test_union_and_reference_timing(self):
        self.assertEqual(union_duration([(0, 1000), (500, 1500), (2000, 2500)]), 2000)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.eaf"
            path.write_text(EAF, encoding="utf-8")
            file = read_eaf(path)
            self.assertEqual(file["tiers"]["IPA"], [(0, 1000)])
            self.assertEqual(file["tiers"]["Nonstandard"], [(0, 1000)])
            rows, totals = summarize(
                [file],
                {
                    "Orthographic": "Orthographic",
                    "IPA": "IPA",
                    "Nonstandard": "Nonstandard Devanagari",
                },
            )
            self.assertEqual(totals["Orthographic"]["coverage_ms"], 1500)
            self.assertEqual(totals["Orthographic"]["sum_ms"], 2000)
            self.assertEqual(totals["IPA"]["annotations"], 1)
            self.assertEqual(rows[0]["timeline_end_ms"], 1500)

    def test_folder_errors_and_recursive_scan(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "sub").mkdir()
            (root / "sub" / "valid.EAF").write_text(EAF, encoding="utf-8")
            (root / "bad.eaf").write_text("<broken", encoding="utf-8")
            self.assertEqual(len(scan_folder(root, False)), 1)
            files = scan_folder(root)
            self.assertEqual(len(files), 2)
            self.assertTrue(files[0].get("error"))
            _, totals = summarize(files, {"IPA": "IPA"})
            self.assertEqual(totals["IPA"]["coverage_ms"], 1000)

    def test_broken_reference_is_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "badref.eaf"
            path.write_text(
                EAF.replace('ANNOTATION_REF="a1"', 'ANNOTATION_REF="missing"'), encoding="utf-8"
            )
            file = read_eaf(path)
            self.assertEqual(file["tiers"]["IPA"], [])
            self.assertTrue(any("Unresolved" in warning for warning in file["warnings"]))


if __name__ == "__main__":
    unittest.main()
