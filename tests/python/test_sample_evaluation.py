import unittest

from scripts.evaluation.run_samples import score_text, summarize_results


class SampleEvaluationTests(unittest.TestCase):
    def test_mandarin_uses_characters_and_ignores_spacing(self):
        score = score_text("你 好，世界", "你好世界", "mandarin")
        self.assertEqual(score["metric"], "CER")
        self.assertEqual(score["reference_units"], 4)
        self.assertEqual(score["errors"], 0)

    def test_empty_completed_output_counts_as_deletions(self):
        score = score_text("halo dunia", "", "indonesian")
        self.assertEqual(score["error_rate_percent"], 100)
        self.assertEqual(score["deletions"], 2)

    def test_corpus_score_weights_reference_units_and_keeps_failures(self):
        records = []
        for reference, hypothesis in [("a", "b"), ("a b c d e f g h i", "a b c d e f g h i")]:
            records.append({"language": "english", "stream": {"success": True}, "accuracy": score_text(reference, hypothesis, "english")})
        records.append({"language": "english", "stream": {"success": False}, "accuracy": None})
        summary = summarize_results(records)["english"]
        self.assertEqual(summary["corpus_error_rate_percent"], 10)
        self.assertEqual(summary["attempted"], 3)
        self.assertEqual(summary["failed"], 1)


if __name__ == "__main__":
    unittest.main()
