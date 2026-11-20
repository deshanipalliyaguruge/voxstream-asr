import unittest

from scripts.evaluation.evaluate_accuracy import word_errors, words


class AccuracyTests(unittest.TestCase):
    def test_case_and_punctuation(self):
        self.assertEqual(word_errors(words("Halo, DUNIA!"), words("halo dunia"))["errors"], 0)

    def test_substitution_deletion_insertion(self):
        for reference, hypothesis, kind in [
            ("a b", "a c", "substitution"),
            ("a b", "a", "deletion"),
            ("a", "a b", "insertion"),
        ]:
            with self.subTest(kind=kind):
                result = word_errors(words(reference), words(hypothesis))
                self.assertEqual(result["errors"], 1)
                self.assertEqual(result[kind], 1)

    def test_declared_number_equivalence(self):
        self.assertEqual(words("14 ribu", {"14": "empat belas"}), words("empat belas ribu"))
        self.assertNotEqual(words("14 ribu"), words("empat belas ribu"))
        self.assertEqual(words("114", {"14": "empat belas"}), ["114"])

    def test_empty_hypothesis(self):
        self.assertEqual(word_errors(["hello"], [])["wer_percent"], 100)

    def test_empty_reference_rejected(self):
        with self.assertRaises(ValueError):
            word_errors([], ["hello"])


if __name__ == "__main__":
    unittest.main()
