# Submission checklist

## Evidence available

| Assignment item | Evidence |
| --- | --- |
| UI, separate backend, paced audio, live text, timing | `frontend/`, `backend/`, README run commands and user-run demos |
| 16 kHz mono PCM, chunk rationale, one call leg per connection | `docs/architecture.md` |
| Qwen3-ASR CPU configuration and C++ investigation | README and `docs/report.md` |
| Latency, CPU, memory, reference accuracy | `docs/evaluation_results.md`, `results/evaluation/summary_60.json`, 60 raw clip records |
| Multiple simultaneous streams and practical observations | `docs/concurrency_results.md`, original and later raw benchmarks |
| Hardware details and measured/estimated distinction | Report and benchmark JSON |
| Estimates for 50, 100, 200, 500, 1,000 call legs | `docs/capacity_estimates.md`; all four source observations considered |
| Architecture and proposed scaling | Current/proposed Mermaid diagrams in `docs/architecture.md` |
| Alternative CPU ASR research | `docs/alternative_asr.md`; explicitly not locally benchmarked |
| Errors and recovery | `docs/reliability.md`; four user-confirmed browser checks |
| Organized code, tools, tests, setup | README, `docs/development.md`, requirements files |
| Automated checks | 16 Python + 8 JavaScript tests passed; installed dependencies passed `pip check` |

All 60 FLEURS clips completed; English WER 10.00%, Mandarin CER 12.59%, and Indonesian WER 23.43%. These are small-subset results, not general accuracy claims. Hallucinated output and poor latency remain documented. Two completed concurrent sessions is not two proven real-time calls. The sizing scenario is unvalidated and deliberately conservative.

## Candidate actions still needed

- Review the README/report and understand the audio flow, timing definitions, error metrics, mutex bottleneck, and sizing assumptions well enough to explain them.
- Recheck the latest UI with one valid sample after the visual changes. Do not describe this as a new performance benchmark unless captured.
- A fresh-machine installation is not verified. If time permits, follow the documented setup in an isolated environment without altering the working one; otherwise retain that limitation.
- Record the required personal introduction/explanation and a working demonstration of all three languages. Personally appear and speak in your own words; a silent screen recording is insufficient.
- Check repository contents and dataset attribution, commit the final intended changes, and confirm the reviewer can access the source and video using the employer's required submission method.
- Confirm the README entry point, report, architecture diagrams, results, and video are included or linked. Do not publish the confidential assignment PDF.

## Suggested video order

This is an outline, not a prescribed duration or a script to read verbatim:

1. Introduce yourself and the assignment goal.
2. Show the architecture: browser, WebSocket, FastAPI receiver/queue, C++ HTTP model service, returned transcripts.
3. Explain 100 ms transport chunks versus four-second inference windows, CPU-only execution, and Q8 model choice.
4. Demonstrate valid English, Mandarin, and Indonesian files. Show transcript updates and explain first text, total time, and final wait. Label repeated fixtures if using them.
5. Show the independent 20-per-language results and explain WER versus CER. Acknowledge Indonesian hallucination and variable startup/request latency.
6. Explain one/two-stream CPU, memory, and latency observations; inference is serialized by the model-service mutex.
7. Present the sizing assumptions and proposed worker scaling. These are estimates, not tested large-call deployments.
8. Briefly show error handling, explain one challenge you actually encountered, and say what you learned and would improve next. Mention assistant/library use honestly if asked.

No video recording, final Git commit/push, or submission has been performed by the assistant.
