import unittest

from converter.tier_names import resolve_names, source_index
from ui.elan_statistics_page import suggested_category


class TierNamesTests(unittest.TestCase):
    def test_project_aliases(self):
        for source in ("Devanagari Script", "Devanagari script", "Orthographic"):
            for dialect in (
                "Dialect Specific",
                "Dialect specific",
                "Dialect Script",
                "Dialect script",
            ):
                names = [source, "IPA", dialect]
                self.assertEqual(
                    resolve_names(names, ["Orthographic", "IPA", "Dialect Script"]), names
                )
                self.assertEqual(source_index([{"id": dialect}, {"id": source}]), 1)
                self.assertEqual(
                    list(map(suggested_category, names)),
                    ["Orthographic", "IPA", "Nonstandard Devanagari"],
                )
