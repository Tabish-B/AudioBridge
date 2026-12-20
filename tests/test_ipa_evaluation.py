"""Check token-based phoneme error rates."""

import unittest

from tools.evaluate_ipa import edit_distance, evaluate


class IPAEvaluationTests(unittest.TestCase):
    def test_distances_and_grouped_rates(self):
        self.assertEqual(edit_distance(["kʰ", "aː"], ["k", "aː", "m"]), 2)
        result = evaluate(
            [
                {"profile": "Hindi", "reference": ["kʰ", "aː"], "prediction": ["k", "aː"]},
                {"profile": "Dialect", "reference": ["m"], "prediction": ["m"]},
            ]
        )
        self.assertEqual(result["Hindi"]["per"], 0.5)
        self.assertEqual(result["Dialect"]["per"], 0)

    def test_empty_reference_is_rejected(self):
        with self.assertRaises(ValueError):
            evaluate([{"reference": [], "prediction": []}])


if __name__ == "__main__":
    unittest.main()
