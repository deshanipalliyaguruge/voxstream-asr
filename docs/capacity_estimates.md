# Capacity and sizing estimates

## Measured evidence

Two short streams completed, but the instrumented runs did not demonstrate sustainable real-time capacity at either one or two streams. Do not describe the two-stream completion result as two supported real-time calls.

Reference hardware: Intel Core i3-1005G1, 2 physical cores / 4 logical CPUs, 7.75 GiB RAM, Windows 11. Runtime: qwen3-asr.cpp CPU with Qwen3-ASR-0.6B Q8; the server was launched with two inference threads. The first pair used the original 15.05125-second English demo; the later pair used the 10.56-second independent FLEURS English clip. Both pairs used paced 100 ms chunks and four-second inference windows. Existing server state was preserved, with no automatic warm-up. Different pairs are not a controlled cold/warm comparison.

| Clip duration (s) | Streams | Aggregate audio (s) | Run duration (s) | Mean system CPU | Peak system CPU | Peak app RSS (MiB) |
| --- | --- | --- | --- | --- | --- | --- |
| 15.05 | 1 | 15.05 | 34.07 | 45.3% | 91.9% | 1050.9 |
| 15.05 | 2 | 30.10 | 56.58 | 79.1% | 100.0% | 1050.0 |
| 10.56 | 1 | 10.56 | 22.88 | 63.5% | 100.0% | 1052.7 |
| 10.56 | 2 | 21.12 | 37.32 | 84.2% | 100.0% | 1048.4 |

Run duration is the longest client completion time among simultaneously started streams, measured from first audio send through completion. This is end-to-end elapsed time, not model RTF or pure inference time. System CPU includes other applications. RSS is sampled process resident memory, may double-count shared pages, and is not committed memory. Approximately stable RSS between one and two streams is consistent with reuse of one model service; per-call memory cannot be reliably inferred from two rounded peaks.

## Provisional throughput-budget scenario

Every value below is an estimate, not a tested configuration or a purchase recommendation. This scenario translates observed elapsed throughput into a deliberately conservative resource budget. It does not establish latency feasibility.

For each measured run:

```text
aggregate audio = audio duration per stream × completed streams
CPU budget per continuous leg = reference logical CPUs × run elapsed / aggregate audio
```

- 15.05s clip, 1-stream observation: 4 × 34.070 / 15.05125 = 9.054 reference CPU equivalents per continuous leg.
- 15.05s clip, 2-stream observation: 4 × 56.576 / 30.10250 = 7.518 reference CPU equivalents per continuous leg.
- 10.56s clip, 1-stream observation: 4 × 22.880 / 10.56000 = 8.667 reference CPU equivalents per continuous leg.
- 10.56s clip, 2-stream observation: 4 × 37.324 / 21.12000 = 7.069 reference CPU equivalents per continuous leg.

Use the largest budget across all four observations, 9.054, and assume an 8-vCPU / 16-GiB server with 70% target utilization. The earlier slower run remains the largest budget, so adding the newer measurements does not change the estimate table:

```text
servers = ceil(call legs × CPU budget / (8 × 0.70))
estimated vCPU = servers × 8
estimated RAM = servers × 16 GiB
```

| Call legs | Estimated vCPU | Estimated RAM (GiB) | Estimated servers | Reason / assumption |
| --- | --- | --- | --- | --- |
| 50 | 648 | 1,296 | 81 | Same measured budget per leg, ideal scaling, 30% headroom; unvalidated |
| 100 | 1,296 | 2,592 | 162 | Same measured budget per leg, ideal scaling, 30% headroom; unvalidated |
| 200 | 2,592 | 5,184 | 324 | Same measured budget per leg, ideal scaling, 30% headroom; unvalidated |
| 500 | 6,472 | 12,944 | 809 | Same measured budget per leg, ideal scaling, 30% headroom; unvalidated |
| 1,000 | 12,936 | 25,872 | 1,617 | Same measured budget per leg, ideal scaling, 30% headroom; unvalidated |

## Assumptions and practical limits

- Future vCPUs have the same effective performance as logical CPUs on the reference laptop; not verified on server hardware.
- Throughput scales linearly with allocated CPU using a future parallel worker design; not verified by this prototype.
- Every call continuously sends speech; no silence/activity discount is applied.
- Server RAM is a planning allocation of 16 GiB, not a measured RAM requirement. Each server would initially run at most four isolated two-thread model workers; approximately 1 GiB observed RSS per model process does not establish committed-memory needs.
- Thirty percent headroom is reserved. No extra server is included for failover, redundancy, traffic spikes, or observability infrastructure.
- This elapsed-throughput method charges the whole machine during stalls; it is not measured inference CPU work and may materially overestimate CPU budgets.
- Additional aggregate throughput does not shorten a single serial request. These server counts cannot guarantee first-text or finalization latency.

The large budgets reflect slow and variable short-run performance, especially the first ASR request. They are not efficient production sizing. More servers cannot by themselves solve poor single-call latency. Before committing infrastructure, measure long-lived warmed workers on the actual server CPU, monitor committed memory and paging as well as RSS, test multiple worker processes and language mixes, and define acceptable latency and queue-growth thresholds. Then re-estimate capacity from sustained throughput and repeatable latency under load.

The prototype was not tested at 50–1,000 calls. No percentile latency, high-availability allowance, sustained-call capacity, or cloud CPU equivalence is claimed.

## Reproduce

```powershell
python -m scripts.evaluation.estimate_capacity
```

Inputs:

- `results/benchmarks/benchmark_1streams_20261120T114954283360Z.json`
- `results/benchmarks/benchmark_2streams_20261120T115421062245Z.json`
- `results/benchmarks/benchmark_1streams_20261120T165330192202Z.json`
- `results/benchmarks/benchmark_2streams_20261120T165753832720Z.json`

Current machine-readable scenario: `results/evaluation/capacity_estimates.json`. The initial two-run scenario remains unchanged under `results/baselines/capacity_estimates.json`. The 60 independent sequential clips provide accuracy and single-stream observations; they are not pooled as simultaneous-load measurements for this sizing formula.
