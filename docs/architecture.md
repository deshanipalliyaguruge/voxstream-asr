# Architecture and engineering decisions

## Implemented system

```mermaid
flowchart LR
    File["Local WAV file"] --> UI["Browser UI · port 3000\nHTML, CSS, JavaScript"]
    UI -->|"Validate WAV; send PCM16\n3,200 bytes every 100 ms"| WS["WebSocket API\n/ws/transcribe"]
    WS --> RX["FastAPI · port 8000\nReceiver for each call leg"]
    RX --> Q["Bounded queue for each call\nFour pending windows"]
    Q --> Worker["Async ASR worker\nFour-second windows"]
    Worker -->|"PCM wrapped as WAV\nHTTP multipart POST"| CPP["C++ ASR service · port 8080\nOne shared inference mutex"]
    CPP --> Model["Qwen3-ASR-0.6B Q8 GGUF\nCPU only · two inference threads"]
    Model --> CPP
    CPP -->|"JSON transcript"| Worker
    Worker -->|"WebSocket transcript events\nCompletion and timing values"| UI
```

The frontend is served separately by `python -m http.server`. The application backend is FastAPI/Uvicorn. The persistent C++ process loads the model once and exposes `/v1/audio/transcriptions`. Audio remains local to these services during inference; initial model/sample downloads require internet access.

One WebSocket connection is one call leg. Its receiver and ASR worker run as separate asynchronous tasks, so an in-progress ASR HTTP request does not stop that connection receiving more audio. No GPU is used in the tested model configuration. The browser reads a selected WAV into memory for validation but sends only its audio payload progressively; it does not upload the complete WAV as one transcription request.

## Audio and transcript flow

1. The browser reads RIFF chunks to locate format information and audio; it does not assume a fixed 44-byte WAV header. It requires uncompressed 16 kHz mono PCM16 and checks sample alignment, duration, and a 24 MiB file-size limit. WAV variants such as extensible-format WAV are not supported in this prototype.
2. The browser sends 100 ms / 3,200-byte PCM chunks, paced against elapsed audio time. This provides regular transport updates without sending a separate model request for every tiny chunk. Large browser scheduling delays produce an error rather than silently pretending to deliver at a steady pace.
3. The backend gathers four seconds / 128,000 bytes per model request. Four seconds is an initial compromise between inference-call overhead, speech context, and first-text delay, not an optimized setting. First text cannot arrive until the first window is collected and transcribed.
4. A separate worker sends each window as a valid WAV to the persistent C++ server. Non-overlapping windows avoid retranscribing the entire accumulated call, but words/sentences crossing boundaries can lose context. This is application-level windowed transcription, not native stateful streaming inference or token streaming.
5. Transcript events include segment text and audio ranges. The browser displays received segments immediately. Sending `end` flushes the final shorter window and waits for queued work before `complete`. A full queue at final flush waits for space; overload while receiving ongoing audio produces an error.
6. Stop closes the connection and preserves displayed partial text. Backend tasks are cancelled on disconnection, but an inference already running inside the C++ service may continue; cancellation does not guarantee immediate CPU release there.

Sessions are capped at 600 seconds. Incoming binary chunks must be nonempty, contain complete two-byte samples, and be at most one second long. These backend checks cannot prove that arbitrary bytes contain valid speech; format interpretation is fixed by the protocol and checked at the browser/file-client boundary.

## Why these technologies

| Component | Reason |
| --- | --- |
| Plain browser JavaScript | File APIs and WebSockets are sufficient; no frontend dependency installation or framework build is needed. |
| FastAPI + Uvicorn | Provides distinct HTTP health routes and asynchronous WebSocket sessions in Python. |
| HTTPX | Asynchronous requests let the receiver continue while awaiting model results. |
| Qwen3-ASR-0.6B | Meets the required model family; the smaller released variant was selected for this limited-memory CPU machine. |
| qwen3-asr.cpp + GGML | A C++ runtime was successfully built on Windows x64 and tested with CPU-only execution. Its persistent server avoids process/model initialization for each window. |
| Q8 GGUF | Reduces weight storage relative to the tested float32 baseline. Conversion kept three unsupported convolution tensors as F16. Speed and accuracy were measured rather than assumed equivalent. |

The observed 11.76-second C++ CLI run and 72.04-second Python transcription use different timing boundaries and are not a controlled runtime speed comparison. Model weights are approximately 1.35 GB on disk; observed RSS is a different measurement and is not a complete committed-memory budget.

## Known bottleneck: serialized model inference

The checked-out runtime's `src/server.cpp` creates an `asr_mutex` and guards `asr.transcribe(...)` with `std::lock_guard`. Multiple HTTP requests may reach the server, but transcription on this model instance is serialized. Concurrent WebSocket sessions therefore do not mean parallel inference. Backend `asr_request_ms` includes HTTP work and any wait for that server lock; per-call `queue_wait_ms` only measures waiting inside the Python queue.

This explains a structural reason for contention. It does not explain every slow first request: paging, runtime initialization, other applications, and CPU scheduling were not isolated. In the measured two-call run, both calls completed but finalization grew to 38.48–41.52 seconds. Sustainable real-time capacity was not demonstrated by these runs.

## Proposed scaling design — not implemented or benchmarked

```mermaid
flowchart LR
    Clients["Browser call legs"] --> LB["WebSocket load balancer\nRoute each session consistently"]
    LB --> A["API instance A\nBounded queues"]
    LB --> B["API instance B\nBounded queues"]
    A --> Scheduler["Worker scheduler\nAdmission limits and fair dispatch"]
    B --> Scheduler
    Scheduler --> W1["Persistent CPU worker 1\nOwn model process"]
    Scheduler --> W2["Persistent CPU worker 2\nOwn model process"]
    Scheduler --> WN["Additional workers / servers"]
    W1 --> Results["Results keyed by call and segment\nPreserve per-call order"]
    W2 --> Results
    WN --> Results
    Results --> A
    Results --> B
    A --> Clients
    B --> Clients
```

- Start with separately warmed model processes and explicit CPU-thread budgets. More workers consume more model memory; avoid assigning every worker all available threads.
- Keep call audio ranges and segment IDs with every job; route results back to the owning WebSocket in order. A shared distributed queue/result channel is a future option, not present in the current code.
- Reject new work when measured latency/queue limits are exceeded. Unlimited queues turn overload into increasingly stale transcripts.
- Measure worker availability, queue age, first-text/finalization latency, resource utilization, and error rate. Scale using sustainable latency and throughput, not merely successful connection counts.
- Benchmark actual target hardware and long calls with multiple languages before adopting the [provisional sizing estimates](capacity_estimates.md). More aggregate servers cannot repair a single window's serial latency without faster inference or a changed streaming design.
- Evaluate speech-aware boundaries or overlapping context with deduplication. Verify the effect on WER/CER and CPU cost; do not suppress unexpected output merely to improve demo appearance.

## Timing definitions

| Measurement | Boundary |
| --- | --- |
| Browser/client first text | First PCM send to receipt of the first nonempty transcript |
| Browser total time to final transcript | First PCM send to receipt of `complete`; includes paced sending and finalization |
| Backend first text | Receipt of first PCM chunk to completion of first nonempty model result |
| Browser/client finalization | Sending `end` to receipt of `complete` |
| Backend finalization | Receipt of `end` to finishing queued windows |
| ASR request | Backend HTTP request start to response completion, including any model-server waiting |
| Queue wait | Window submission to the start of its ASR HTTP request; final-tail admission waiting is also included |

No percentile-latency or production-scale claims are made from these small tests.
