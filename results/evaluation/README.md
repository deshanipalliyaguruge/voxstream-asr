# Independent-sample evaluation results

FLEURS runs are created here by `python -m scripts.evaluation.run_samples`.
Each uniquely named run folder contains `run.json` plus per-clip results with
references, hypotheses, WER/CER, latency, and CPU/RSS samples. The initial live
pilot and all three 20-clip runs completed. See `summary_60.json` and
`docs/evaluation_results.md` for the verified combined summary. Initial single-sample accuracy
is under `results/baselines/`, and separate concurrency/performance benchmarks
are under `results/benchmarks/`. Failed clips are not counted as successful
accuracy evaluations; inspect completion/failure/not-attempted counts.
