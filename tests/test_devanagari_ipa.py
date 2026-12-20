"""Tests for reviewable Hindi predictions and local pronunciation profiles."""

import tempfile
import unittest
from pathlib import Path

from converter.devanagari_ipa import (
    PronunciationStore,
    convert_word,
    inspect_spelling,
    is_word,
    predict_word,
    tokenize,
)


class DevanagariIPATests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "dictionary.json"
        self.store = PronunciationStore(self.path)

    def tearDown(self):
        self.temp.cleanup()

    def test_reference_and_unicode_equivalence(self):
        for word, ipa in [
            ("पानी", "paːniː"),
            ("किताब", "kɪt̪aːb"),
            ("कमल", "kəməl"),
            ("फ़िल्म", "fɪlm"),
            ("फ़िल्म", "fɪlm"),
        ]:
            with self.subTest(word=word):
                self.assertEqual(
                    convert_word(word, "Standard Hindi", self.store)[:2], (ipa, "Reference")
                )

    def test_schwa_and_nukta_predictions_need_review(self):
        self.assertEqual(predict_word("लड़का")[0], "ləɽkaː")
        self.assertEqual(predict_word("क़लम")[0], predict_word("क़लम")[0])
        self.assertEqual(convert_word("लड़का", "Standard Hindi", self.store)[1], "Needs review")
        self.assertIn("�", predict_word("त़")[0])

    def test_custom_profile_does_not_assume_hindi(self):
        self.assertEqual(
            convert_word("पानी", "Custom dialect", self.store)[:2], ("", "Needs review")
        )
        self.store.save("Custom dialect", "फ़िल्म", "pʰɪlm")
        reloaded = PronunciationStore(self.path)
        self.assertEqual(
            convert_word("फ़िल्म", "Custom dialect", reloaded)[:2], ("pʰɪlm", "Verified")
        )
        self.assertEqual(convert_word("फ़िल्म", "Standard Hindi", reloaded)[1], "Reference")

    def test_alternatives_and_mapping_require_review(self):
        self.store.replace(
            {
                "Custom dialect": {"क": ["k", "q"]},
                "_mappings": {"Custom dialect": {"nukta": {"क": "kʼ"}}},
            }
        )
        self.assertEqual(convert_word("क", "Custom dialect", self.store)[1], "Needs review")
        self.assertEqual(convert_word("क़", "Custom dialect", self.store)[0], "kʼə")
        with self.assertRaises(ValueError):
            self.store.replace({"Custom dialect": {"क": "k"}})

    def test_named_dialect_profiles_are_independent(self):
        self.store.replace({"Doda local": {"फ़िल्म": ["pʰɪlm"]}, "Other dialect": {}})
        loaded = PronunciationStore(self.path)
        self.assertIn("Doda local", loaded.profiles())
        self.assertEqual(convert_word("फ़िल्म", "Doda local", loaded)[:2], ("pʰɪlm", "Verified"))
        self.assertEqual(convert_word("फ़िल्म", "Other dialect", loaded)[1], "Needs review")

    def test_unusual_spelling_and_other_scripts_are_flagged(self):
        for word in ("किि", "्क", "त़", "क‍म"):
            with self.subTest(word=word):
                self.assertTrue(inspect_spelling(word))
                self.assertEqual(
                    convert_word(word, "Standard Hindi", self.store)[1], "Needs review"
                )
        self.assertEqual(convert_word("123", "Standard Hindi", self.store)[1], "Needs review")
        self.assertEqual(convert_word("English", "Standard Hindi", self.store)[1], "Needs review")
        self.store.save("Custom dialect", "त़", "t̪ʼ")
        self.assertEqual(convert_word("त़", "Custom dialect", self.store)[1], "Verified")

    def test_tokenization_preserves_punctuation_and_joiners(self):
        text = "नमस्ते।  क्‍षि, १२३\nफ़िल्म"
        parts = tokenize(text)
        self.assertEqual("".join(parts), text)
        self.assertTrue(any(is_word(part) and "‍" in part for part in parts))
        self.assertFalse(is_word("१२३"))


if __name__ == "__main__":
    unittest.main()
