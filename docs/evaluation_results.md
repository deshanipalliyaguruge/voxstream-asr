# Independent-sample evaluation results

Three sequential single-stream runs, 20 distinct FLEURS test sentences per language; English pilot excluded. Not a concurrency test or general model accuracy benchmark.

## Accuracy and latency

All 60 selected clips completed; no failures or unattempted clips. The earlier one-clip English pilot is not pooled into these results.

| Language | Clips | Audio duration range | Accuracy (corpus) | First-text median | Total-completion median | Final-wait median |
| --- | --- | --- | --- | --- | --- | --- |
| English | 20/20 | 4.32–15.56 s | WER 10.00% | 7.13 s | 13.05 s | 3.18 s |
| Mandarin | 20/20 | 5.04–18.44 s | CER 12.59% | 7.06 s | 13.94 s | 2.86 s |
| Indonesian | 20/20 | 5.22–22.56 s | WER 23.43% | 7.19 s | 14.80 s | 3.30 s |

First text and total completion start at the first PCM send. Final wait starts when `end` is sent. These periods overlap and must not be added together. Total time includes audio sending; longer recordings naturally increase it. Corpus rates use summed edits / summed reference units, not mean clip percentages. English/Indonesian WER and Mandarin CER cannot be compared as interchangeable percentages.

Audio duration range describes the individual recordings, not the total length of the dataset. Latency medians summarize the 20 per-clip measurements; they are not a single recording's duration. Subtracting separately calculated medians does not generally give the median difference. Individual audio durations and timings remain in the raw clip records.

## CPU and memory

| Language | App CPU weighted mean / peak | System CPU weighted mean / peak | App RSS weighted mean / peak (MiB) | ASR RSS peak (MiB) |
| --- | --- | --- | --- | --- |
| English | 27.54% / 52.35% | 61.90% / 100.00% | 1046.00 / 1057.29 | 1031.58 |
| Mandarin | 28.94% / 73.25% | 54.32% / 100.00% | 1047.56 / 1057.28 | 1031.04 |
| Indonesian | 31.12% / 58.17% | 53.66% / 100.00% | 1046.43 / 1060.07 | 1032.41 |

CPU 100% means all four logical CPUs. Application CPU/RSS covers detected ASR and backend processes; system CPU includes other applications. Means are weighted by actual per-clip sampling intervals; between-clip gaps are excluded. Samples are approximately 0.5 seconds apart. RSS sums resident pages, can double-count shared memory, and does not show disk-backed committed memory. All recorded samples had readable monitored processes.

## Interpretation and limitations

- These are measured single-stream application results, not pure model-only inference or a guarantee for long calls.
- First-text latency is normally dominated by the four-second buffering interval plus model request time. Outliers remain in the results.
- Indonesian clip `id_id_test_017` has WER above 100%. Insertions can make edit count exceed the number of reference words; this is valid WER and is not clipped or discarded. Inspect its saved hypothesis and edits.
- Normalization applies NFKC, casefold, and punctuation/symbol separators; Mandarin scoring removes whitespace and compares characters. Number words/digits and simplified/traditional variants are not equated.
- The 20 sentences per language are a deterministic convenience subset, not guaranteed distinct speakers or representative accuracy. No controlled warm-up/idle baseline or repeated trials were performed.
- Previously saved startup-sensitive baselines and concurrency measurements remain separate evidence; these later runs must not be retroactively described as controlled cold/warm experiments.

## Evidence and reproduction

- English: `results/evaluation/fleurs_english_20261120T160132696180Z/run.json` and the 20 accompanying clip records.
- Mandarin: `results/evaluation/fleurs_mandarin_20261120T161549755155Z/run.json` and the 20 accompanying clip records.
- Indonesian: `results/evaluation/fleurs_indonesian_20261120T162915061589Z/run.json` and the 20 accompanying clip records.

```powershell
python -m scripts.evaluation.summarize_samples
```

This recomputes summaries only; it does not rerun inference. Raw run files are not changed. The machine-readable summary is `results/evaluation/summary_60.json`.
