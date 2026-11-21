# CPU multilingual speech-to-text: project report

Prepared 20 November 2026. Independent reference-based evaluation is complete for 20 clips in each language. Final reproducibility review and the personal presentation video remain outstanding. Reported measurements and limitations below are actual observations; untested sizing assumptions are identified separately.

## Goal and implemented approach

The prototype accepts a local WAV file, sends its PCM audio progressively at approximately real-call speed, processes it with Qwen3-ASR on CPU, and returns transcript segments and latency information to a browser. English, Mandarin Chinese, and Bahasa Indonesia samples completed through the browser. The frontend, Python application backend, and persistent C++ inference service are separate logical components.

Plain HTML/CSS/JavaScript supplies file selection, validation, Start/Stop, progress, transcript display, and latency metrics. FastAPI/Uvicorn receives WebSocket audio and manages one call leg per connection. HTTPX sends buffered audio to `qwen3-asr.cpp`, which uses GGML and a Qwen3-ASR-0.6B Q8 GGUF model. Technology choices and both current/scaling diagrams are in [architecture.md](architecture.md).

The preferred input is 16 kHz mono, 16-bit Linear PCM WAV. The browser locates the WAV audio payload and sends 100 ms chunks (3,200 bytes). The backend transcribes non-overlapping four-second windows (128,000 bytes), wrapping each as WAV. This balances context and request overhead against initial buffering delay. The interval is an initial choice, not a tuned optimum. A separate receiver continues accepting audio while a worker waits for ASR results. The last shorter window is flushed on `end`.

This is application-level windowed transcription, not native stateful model streaming. Boundaries can split words and sentences. Each call has at most four queued windows; active-stream overload produces an error. At finalization, the tail waits for queue space. Calls are limited to ten minutes. Stop cancels the session; Start begins a fresh session rather than resuming.

## Hardware, model, and runtime

| Item | Tested configuration |
| --- | --- |
| CPU | Intel Core i3-1005G1, nominal 1.20 GHz |
| Cores | 2 physical / 4 logical |
| RAM | 7.75 GiB reported by the benchmark |
| OS | Windows 11, 64-bit, build 26200 |
| Python | 3.12.4 |
| Main model | Qwen3-ASR-0.6B |
| Baseline | Python Qwen package, CPU float32 |
| Selected runtime | Windows x64 Release build of qwen3-asr.cpp with GGML |
| Quantization | Q8 GGUF; three unsupported convolution tensors retained as F16 |
| Model file | Approximately 1.35 GB, 612 tensors converted |
| Server settings | CPU-only build; 2 inference threads; maximum 128 generated tokens per request |

GPU backends were disabled for the C++ build. Python checks reported a CPU PyTorch build, no CUDA, and a CPU model device. A Python float32 load failed once under memory pressure and later succeeded after memory was freed. That configuration was too slow for the intended streaming behavior, so a C++ CPU runtime was investigated, built, and used successfully.

## Measurement method

Audio delivery is paced independently of incoming transcript events. First-text latency is measured from first audio send to receipt of the first nonempty transcript. Finalization latency runs from sending `end` to receiving completion. Backend queue wait and ASR HTTP request durations are also recorded; an ASR request includes any waiting inside the C++ server.

`scripts/benchmarks/benchmark.py` sends actual paced streams and samples CPU/process RSS approximately every 0.5 seconds through finalization. System CPU includes unrelated applications. Application CPU is normalized across four logical CPUs. RSS sums detected ASR/backend processes, can double-count shared pages, and is not committed memory. There is no automatic warm-up. Runs are short observations, not repeated controlled performance trials or percentile estimates.

## Results actually observed

### Main evaluation: 60 independent FLEURS clips

Each language was evaluated in a separate sequential single-stream run using 20 distinct reference sentences from the pinned FLEURS test subset. All 60 completed with no failures. The earlier one-clip English pilot is excluded. Scores were recomputed from saved references/hypotheses and checked against the saved per-clip/run summaries.

| Language | Clips | Audio duration range | Accuracy (corpus) | First-text median | Total-completion median | Final-wait median |
| --- | --- | --- | --- | --- | --- | --- |
| English | 20 | 4.32–15.56 s | WER 10.00% | 7.13 s | 13.05 s | 3.18 s |
| Mandarin | 20 | 5.04–18.44 s | CER 12.59% | 7.06 s | 13.94 s | 2.86 s |
| Indonesian | 20 | 5.22–22.56 s | WER 23.43% | 7.19 s | 14.80 s | 3.30 s |

Audio duration range refers to individual clips, not combined dataset duration. Total completion includes audio sending and the final wait. Each latency median summarizes 20 measured clips; it is not a single clip's duration. Separately calculated medians cannot generally be subtracted to recover median final wait. All individual durations/timings remain in raw records. Corpus scores use 44 / 440 word edits for English, 84 / 667 character edits for Mandarin, and 93 / 397 word edits for Indonesian.

| Language | Mean application CPU | Peak application RSS |
| --- | --- | --- |
| English | 27.54% | 1,057.29 MiB |
| Mandarin | 28.94% | 1,057.28 MiB |
| Indonesian | 31.12% | 1,060.07 MiB |

CPU means are weighted by raw sampling intervals over the measured sessions, with 100% representing all four logical CPUs. App RSS combines the backend/model service and is not committed memory. Corpus error rates use total edits / total reference units. No common cross-language score is reported because WER and CER measure different units. Normalization does not equate number words/digits or simplified/traditional variants.

Indonesian `id_id_test_017` produced unrelated English/Chinese text and WER 107.69% (14 edits, including 12 insertions, against 13 reference words). WER can exceed 100% and this failure of recognition quality remains included. The convenience subset and uncontrolled existing server state limit generalization; these runs are not controlled cold/warm experiments or concurrency measurements. See [the full evaluation summary](evaluation_results.md) and `results/evaluation/summary_60.json` for raw-run links, CPU/memory tables, ranges, and caveats.

The following sections retain earlier development baselines as historical observations, not replacements for this 60-clip evaluation.

### Whole-file baseline

| Configuration | Audio duration | Time | Boundary |
| --- | --- | --- | --- |
| Python float32, original 48 kHz audio | 15.05 s | 107.93 s | Transcription after model loading |
| Python float32, converted 16 kHz audio | 15.05 s | 72.04 s | Transcription after model loading |
| C++ Q8 CLI, converted audio | 15.05 s | 11.76 s | Entire process including model loading |

The C++ CLI elapsed/audio ratio was 0.78 for that observation. Different timing boundaries and machine conditions prevent a controlled speedup claim, and a whole-file ratio below one does not establish streaming latency. Resampling alone cannot be credited for the difference between Python runs.

### User-observed browser demonstrations

| Audio | Duration | First text | Finalization |
| --- | --- | --- | --- |
| English | 15.05 s | 7.74 s | 2.51 s |
| Original Mandarin demo | 4.20 s | 6.76 s | 3.33 s |
| Original synthetic Indonesian demo | 4.11 s | 13.04 s | 9.69 s |
| Repeated Mandarin fixture | 22.02 s | 7.11 s | 2.63 s |
| Repeated synthetic Indonesian fixture | 21.55 s | 7.98 s | 5.44 s |

The longer fixtures repeat existing speech five times with 250 ms pauses; they demonstrate delivery over time, not independent language-accuracy samples. The short Mandarin/Indonesian recordings ended before first text arrived. First text arrived before sending finished in the longer recorded browser demonstrations. Other runs were much slower, so these selected observations are not latency guarantees.

### Instrumented concurrency measurements

| Measurement | One call leg | Two simultaneous call legs |
| --- | --- | --- |
| Completed / attempted | 1 / 1 | 2 / 2 |
| Mean system CPU | 45.3% | 79.1% |
| Peak system CPU | 91.9% | 100.0% |
| Peak application CPU, machine-normalized | 50.8% | 56.9% |
| Peak application RSS | 1,050.9 MiB | 1,050.0 MiB |
| Peak ASR RSS | 1,029.9 MiB | 1,030.0 MiB |
| First text | 24.91 s | 23.20–31.55 s |
| Finalization | 19.02 s | 38.48–41.52 s |
| Longest client completion time | 34.07 s | 56.58 s |

Sources: `results/benchmarks/benchmark_1streams_20261120T114954283360Z.json` and `results/benchmarks/benchmark_2streams_20261120T115421062245Z.json`. Resource sampling was complete for both recorded runs. The model service is shared, which is consistent with similar RSS peaks; two measurements cannot establish incremental per-call memory.

Two concurrent short streams completed, but sustainable real-time capacity was not demonstrated at one or two streams in these instrumented runs. Testing higher counts was stopped because CPU saturated and latency/backlog had already become excessive. This establishes a practical observed limit under the tested conditions, not the maximum possible capability after optimization.

### Additional concurrency check with the FLEURS subset

A later comparison used `samples/evaluation/english/001.wav` (10.56 seconds). One stream completed with first text 17.50 seconds, final wait 12.33 seconds, mean system CPU 63.5%, and peak application RSS 1,052.7 MiB. Two concurrent streams both completed with first text 14.71/23.31 seconds and final wait 24.36/26.76 seconds; mean system CPU was 84.2% and peak application RSS was 1,048.4 MiB. System CPU reached 100% in both runs. Total completion increased from 22.88 seconds to 34.92/37.32 seconds. Server/background state was not controlled, so the one earlier first-text result under concurrency is not an improvement claim. See [concurrency results](concurrency_results.md) for evidence and measurement boundaries. Sustainable real-time capacity remains unestablished; higher loads were not pursued given the existing latency and CPU observations.

## Accuracy and known recognition failures

### Initial synthetic-sample baseline

The synthetic Indonesian sample uses the source's [published reference](https://github.com/ARBO-TEAM/arboTTS#-audio-samples-listen-directly), not a transcript independently checked by a fluent listener. Exact user-pasted outputs are preserved in `evaluation/indonesian.json`.

| Indonesian hypothesis | Basic WER | Number-normalized WER |
| --- | --- | --- |
| Whole-file C++ | 20.00% | 6.67% |
| Four-second browser windows | 20.00% | 20.00% |

Both scores normalize Unicode, case, punctuation, and symbols. Number-normalized scoring additionally equates only `14` and `empat belas`. The reference has 15 words; normalized whole-file output has one word error, while windowed output has three edits. WER details and normalization rules are saved in `results/baselines/indonesian_accuracy.json`. No general Indonesian accuracy claim follows from one synthetic clip.

Repeated Indonesian output also hallucinated unrelated English text in the 4–8 second window. A later diagnostic completed with first text at 33.18 seconds and finalization at 29.71 seconds; its first ASR request took 29.26 seconds. These limitations are preserved in `results/baselines/indonesian_stream_diagnostic.json`. Window splitting is a plausible contributor to some errors, not an established sole cause. The later FLEURS evaluation above provides reference comparisons for all three languages; model-generated text was not used as independent ground truth.

## Capacity estimates — not measured deployments

The required sizing scenario uses the largest measured elapsed-throughput budget across four observations (the original and FLEURS one/two-stream pairs): approximately 9.054 reference logical CPU equivalents per continuously active call. The earlier slower run remains the largest, so incorporating the new pair leaves the table unchanged. The scenario assumes 8-vCPU / 16-GiB servers, 70% target utilization, ideal scaling, and reference-equivalent per-vCPU performance. RAM is an assumed server allocation, not a measured requirement. The method charges the entire machine through stalls and finalization; it is not measured inference CPU-seconds and can overestimate resource needs considerably. The 60 sequential accuracy runs are not counted as simultaneous-load evidence.

| Call legs | Estimated vCPU | Estimated RAM (GiB) | Estimated servers |
| --- | --- | --- | --- |
| 50 | 648 | 1,296 | 81 |
| 100 | 1,296 | 2,592 | 162 |
| 200 | 2,592 | 5,184 | 324 |
| 500 | 6,472 | 12,944 | 809 |
| 1,000 | 12,936 | 25,872 | 1,617 |

These deliberately conservative throughput budgets are not efficient production sizing or validated real-time configurations. No such deployment was run. Adding aggregate servers does not automatically fix single-request latency. CPU equivalence, worker parallelism, sustained throughput, committed memory, and acceptable latency must be validated on target hardware. Formulas, assumptions, and exclusions are in [capacity_estimates.md](capacity_estimates.md) and can be regenerated with `python -m scripts.evaluation.estimate_capacity`. The revised scenario is `results/evaluation/capacity_estimates.json`; the original baseline JSON is preserved.

## Reliability, bottlenecks, and improvements

Sixteen Python and eight JavaScript automated tests passed in the latest verification. They cover WAV parsing, PCM validation, paced payload delivery, Stop, disconnects, ASR failure, queue overload, final-tail handling, WER/CER/corpus scoring, and benchmark result handling, using simulated inference where appropriate. The installed environment also passed `pip check`; a clean-machine installation has not been demonstrated. User-run browser checks passed for invalid format, Stop/fresh restart, backend failure/recovery, and model-service failure/recovery. See [reliability.md](reliability.md).

The C++ server guards inference with a mutex: concurrent calls share one inference slot. Per-call bounded queues control buffering but cannot increase model throughput. A future design would use independently warmed model processes, fair dispatch, admission limits, per-call result ordering, and load balancing. Thread and memory budgets must be explicit. The scaling diagram is proposed, not implemented. Python cancellation does not guarantee that an already-running C++ inference stops immediately.

Next improvements are speech-aware boundaries or overlapping context with deduplication; tests with longer independent human recordings in all three languages; isolated warm-up/paging measurements; and sustained multi-process benchmarks. Unexpected transcripts should be reported rather than hidden. The 128-token cap may truncate unusually dense windows; it needs validation with broader samples.

## Alternative and lessons

[Alternative research](alternative_asr.md) examines multilingual Whisper with faster-whisper/CTranslate2 CPU INT8. Smaller models may reduce compute/memory at an accuracy cost, but this alternative was not locally benchmarked and is not claimed faster here. Qwen3-ASR remains the required main model.

The prototype demonstrates end-to-end ownership across audio, browser APIs, asynchronous networking, model integration, and measurement. The key lessons are that transport chunk size differs from model window size; concurrent sessions need not mean parallel inference; completion is not proof of real-time capacity; and reference provenance, startup effects, and measurement boundaries matter when explaining results.
