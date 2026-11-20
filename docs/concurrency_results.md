# Concurrency check with an independent evaluation clip

Actual local measurements using `samples/evaluation/english/001.wav` (10.56 seconds), Qwen3-ASR-0.6B Q8 CPU inference, 100 ms transport chunks, four-second inference windows, and the shared C++ model service. The server launch configuration uses two inference threads. These are one one-stream run and one two-stream run; server warm-up/background conditions were not controlled.

| Measurement | One stream | Two simultaneous streams |
| --- | --- | --- |
| Completed / attempted | 1 / 1 | 2 / 2 |
| Failed | 0 | 0 |
| Mean system CPU (sample mean) | 63.5% | 84.2% |
| Peak system CPU | 100.0% | 100.0% |
| Peak app CPU, normalized to machine | 52.2% | 61.4% |
| Peak application RSS | 1,052.7 MiB | 1,048.4 MiB |
| Peak ASR RSS | 1,030.3 MiB | 1,029.7 MiB |
| First text | 17.50 s | 14.71 s / 23.31 s |
| Final wait after sending | 12.33 s | 24.36 s / 26.76 s |
| Total client completion | 22.88 s | 34.92 s / 37.32 s |

Sampling was complete for monitored processes. System CPU includes other applications. Application CPU covers the detected backend/model processes; 100% represents all four logical CPUs. RSS is sampled resident memory, not committed or unique physical memory. The slightly smaller two-stream RSS peak is ordinary measurement variation, not evidence that concurrency reduces memory needs. These benchmark CPU means are simple sample means; the independent 60-clip summary separately uses interval-weighted means.

## Interpretation

- Two short call legs completed, but final wait increased to roughly twice the single-stream observation. Neither run delivered its first text before the 10.56-second audio ended.
- The checked-out C++ service serializes inference with a mutex, so two sessions share one model-inference slot. A second connection does not create another model worker.
- First text for one two-stream session was earlier than in the separate one-stream run. Uncontrolled server/background state and scheduling prevent a claim that concurrency improved latency.
- The model is shared, so there is no observed second full model allocation. The measurements do not establish a reliable per-call memory increment.
- Higher loads were not pursued after high system CPU and excessive finalization were observed. Two completed streams is not a demonstrated sustainable real-time capacity of two calls; sustainable capacity remains unestablished under these conditions.

## Evidence and reproduction

Raw files, preserved unchanged:

- `results/benchmarks/benchmark_1streams_20261120T165330192202Z.json`
- `results/benchmarks/benchmark_2streams_20261120T165753832720Z.json`

```powershell
python -m scripts.benchmarks.benchmark --audio samples/evaluation/english/001.wav --streams 1
python -m scripts.benchmarks.benchmark --audio samples/evaluation/english/001.wav --streams 2
```

Run these separately, without competing transcriptions. Re-running creates new evidence; it does not overwrite these observations. These results supplement the earlier demo-audio concurrency tests and do not retroactively change the inputs used in the existing provisional sizing scenario.
