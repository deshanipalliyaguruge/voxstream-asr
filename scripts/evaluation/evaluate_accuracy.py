"""Word error rate against a saved reference; uses only the standard library."""

import argparse
import json
import re
import unicodedata
from pathlib import Path


def words(text, number_equivalences=None):
    text = unicodedata.normalize("NFKC", text).casefold()
    # Punctuation and symbols become separators; Unicode letters are retained.
    text = "".join(char if char.isalnum() or char.isspace() else " " for char in text)
    for number, spoken in (number_equivalences or {}).items():
        text = re.sub(r"\b" + re.escape(number) + r"\b", spoken, text)
    return text.split()


def word_errors(reference, hypothesis):
    if not reference:
        raise ValueError("WER requires a nonempty reference.")
    n, m = len(reference), len(hypothesis)
    costs = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        costs[i][0] = i
    for j in range(m + 1):
        costs[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            costs[i][j] = min(
                costs[i - 1][j] + 1,
                costs[i][j - 1] + 1,
                costs[i - 1][j - 1] + (reference[i - 1] != hypothesis[j - 1]),
            )

    i, j = n, m
    edits = []
    while i or j:
        if i and j and reference[i - 1] == hypothesis[j - 1] and costs[i][j] == costs[i - 1][j - 1]:
            i, j = i - 1, j - 1
        elif i and j and costs[i][j] == costs[i - 1][j - 1] + 1:
            edits.append({"type": "substitution", "reference": reference[i - 1], "hypothesis": hypothesis[j - 1]})
            i, j = i - 1, j - 1
        elif i and costs[i][j] == costs[i - 1][j] + 1:
            edits.append({"type": "deletion", "reference": reference[i - 1]})
            i -= 1
        else:
            edits.append({"type": "insertion", "hypothesis": hypothesis[j - 1]})
            j -= 1
    counts = {kind: sum(edit["type"] == kind for edit in edits) for kind in ("substitution", "deletion", "insertion")}
    return {
        "reference_words": n,
        "errors": costs[n][m],
        **counts,
        "wer_percent": round(100 * costs[n][m] / n, 2),
        "edits": list(reversed(edits)),
    }


def evaluate(sample):
    results = []
    for hypothesis in sample["hypotheses"]:
        record = {"name": hypothesis["name"], "provenance": hypothesis["provenance"]}
        if hypothesis["text"] is None:
            record["status"] = "pending exact transcript"
        else:
            record["status"] = "scored"
            record["basic"] = word_errors(words(sample["reference"]), words(hypothesis["text"]))
            mapping = sample.get("number_equivalences", {})
            record["number_normalized"] = word_errors(
                words(sample["reference"], mapping), words(hypothesis["text"], mapping)
            )
        results.append(record)
    return {
        "sample": sample,
        "method": "WER = (substitutions + deletions + insertions) / reference words. Both scores ignore case, punctuation and symbols and apply Unicode NFKC. Only the number-normalized score additionally applies the listed sample-specific number equivalences. No model inference is run.",
        "limitation": "One synthetic clip and a published reference do not establish general Indonesian accuracy. Error counts can depend on alignment tie-breaking; total edit distance is minimal.",
        "results": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", type=Path, default=Path("evaluation/indonesian.json"))
    parser.add_argument("--output", type=Path, default=Path("results/baselines/indonesian_accuracy.json"))
    args = parser.parse_args()
    report = evaluate(json.loads(args.sample.read_text(encoding="utf-8")))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for result in report["results"]:
        if result["status"] != "scored":
            print(f"{result['name']}: {result['status']}")
            continue
        print(f"{result['name']}: basic WER {result['basic']['wer_percent']:.2f}%; "
              f"number-normalized WER {result['number_normalized']['wer_percent']:.2f}%")
    print(f"Saved: {args.output}")


if __name__ == "__main__":
    main()
