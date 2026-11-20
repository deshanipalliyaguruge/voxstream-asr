# Tetherfi CPU Speech-to-Text Prototype

Project documents: [Architecture and scaling diagrams](docs/architecture.md) · [Alternative CPU ASR research](docs/alternative_asr.md) · [Capacity estimates](docs/capacity_estimates.md) · [Reliability checks](docs/reliability.md).

The consolidated [project report](docs/report.md) summarizes implementation, measured results, reliability, limitations, and explicitly provisional sizing. It currently flags English/Mandarin quantitative accuracy and the personal video as outstanding.

Work in progress: a multilingual speech-to-text application using Qwen3-ASR on CPU, with a separate Python backend and C++ inference service.

## Current status

- English transcription verified using Qwen3-ASR-0.6B with Python float32 inference and a quantized Q8 GGUF model.
- Persistent C++ HTTP transcription service verified.
- FastAPI backend and ASR connectivity health checks implemented.
- Paced WebSocket audio delivery verified (15.05 seconds of audio sent in 15.06 seconds).
- WebSocket-to-ASR integration verified with four-second windows, a bounded queue, transcript events, and end-of-stream flushing.
- Browser UI supports validated WAV selection, Start/Stop, paced 100 ms PCM chunks, live transcript display, sending progress, and latency metrics. Browser transcription completed for English, Mandarin, and a synthetic Indonesian sample.
- Python PCM-to-WAV client successfully calls the C++ transcription endpoint.

Repeated longer Mandarin/Indonesian progressive demos, CPU/RSS monitoring, one/two-call measurements, provisional sizing, and live reliability checks are complete. English/Mandarin reference-based accuracy, final reproducibility review, and the candidate's personal presentation video remain outstanding. The report explicitly documents variable latency and Indonesian recognition errors.

## Components

```text
Implemented:
WebSocket client --> FastAPI receiver --> bounded queue --> ASR worker
Python ASR client --> C++ HTTP server --> Qwen3-ASR-0.6B Q8 --> transcript

Planned integration:
Browser --> WebSocket --> FastAPI audio windows --> C++ ASR service
Browser <-- transcript updates and latency <-- FastAPI
```

Each WebSocket connection represents one call leg. The initial transport format is raw 16 kHz mono signed 16-bit little-endian PCM, with 100 ms chunks (3,200 bytes). These bytes do not include a WAV header. The ASR client wraps buffered PCM in a WAV container before sending it to the model service. A separate worker transcribes non-overlapping four-second windows while the receiver continues accepting audio. The final shorter window is flushed on `end`. This is windowed transcription, not native stateful model streaming; words cut at window boundaries may lose context. The per-stream queue holds at most four pending windows, and sessions are limited to 600 seconds. Overload produces an error rather than unlimited buffering.

Transcript events include the window's audio range, queue wait, and ASR HTTP request duration. `first_text_ms` measures from receipt of the first audio chunk to the first nonempty model result. `finalization_ms` measures from receipt of `end` to completion of all windows. These are backend timings and exclude result delivery to the browser.

## Project layout

```text
backend/
  main.py                 FastAPI health routes and WebSocket transport
  asr_client.py           PCM-to-WAV HTTP transcription client
  streaming.py            Concurrent audio receiver and window transcription worker
  check_model.py          Python CPU model-loading check
  test_transcription.py   Python whole-file transcription baseline
  check_websocket.py      WebSocket transport smoke check
  check_paced_stream.py   Send WAV audio in paced 100 ms chunks
  test_streaming.py       Protocol checks with mocked inference
frontend/                 Plain HTML/CSS/JavaScript UI and WAV parser
external/qwen3-asr.cpp/    Third-party C++ runtime and build outputs (excluded)
models/                   Converted model weights (excluded)
samples/                  Local test audio
docs/                     Assignment documents; PDFs excluded
```

## Development environment

Initial tests were performed on Windows 11 Home, 64-bit, with an Intel Core i3-1005G1 (2 physical cores, 4 logical processors) and approximately 7.7 GB RAM. Python 3.12.4 and Visual Studio 2022 x64 C++ tools were used. Inference uses two CPU threads and a maximum of 128 generated tokens for the current sample.

## Setup on Windows

Run commands from the project root. Model downloads require internet access. Keep several gigabytes of disk space and available memory for weights, conversion, and inference.

### Python environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu
python -m pip install numpy qwen-asr gguf fastapi "uvicorn[standard]" httpx psutil
```

These are the initial setup commands, not a dependency lock file. Reproducible dependency versions will be recorded as the implementation stabilizes.

### C++ runtime

Install Visual Studio 2022 with C++ build tools and CMake. Open Developer PowerShell for VS 2022 and select the x64 environment:

```powershell
& "C:\Program Files\Microsoft Visual Studio\2022\Community\Common7\Tools\Launch-VsDevShell.ps1" -Arch amd64 -HostArch amd64 -SkipAutomaticLocation
```

Adjust that path if Visual Studio is installed elsewhere. In the project root:

```powershell
git clone --recursive https://github.com/predict-woo/qwen3-asr.cpp.git external/qwen3-asr.cpp
cmake -S external/qwen3-asr.cpp -B external/qwen3-asr.cpp/build -G "Visual Studio 17 2022" -A x64 -DGGML_CUDA=OFF -DGGML_VULKAN=OFF -DGGML_METAL=OFF -DQWEN3_ASR_TEST=OFF
cmake --build external/qwen3-asr.cpp/build --config Release --target qwen3-asr-cli qwen3-asr-server --parallel 2
```

### Model weights

With the Python virtual environment active, download/load the original model on CPU:

```powershell
python backend/check_model.py
```

The Python float32 baseline can run out of memory on this machine if other applications consume available RAM. Stop baseline model processes before starting the C++ service.

Locate the cached model and convert it using the runtime's converter:

```powershell
$modelSnapshot = python -c "from huggingface_hub import snapshot_download; print(snapshot_download('Qwen/Qwen3-ASR-0.6B', local_files_only=True))"
New-Item -ItemType Directory -Force models
python external/qwen3-asr.cpp/scripts/convert_hf_to_gguf.py --input "$modelSnapshot" --output models/qwen3-asr-0.6b-q8_0.gguf --type q8_0
```

The tested conversion included all 612 tensors and produced an approximately 1.35 GB file. Three convolution tensors fell back to F16 when Q8 quantization was unsupported for their shapes.

## Run the services

### Terminal 1: C++ model service

Run from the project root in Developer PowerShell:

```powershell
.\external\qwen3-asr.cpp\build\Release\qwen3-asr-server.exe -m models/qwen3-asr-0.6b-q8_0.gguf --host 127.0.0.1 --port 8080 -t 2 --max-tokens 128 --max-upload-mb 10
```

Leave this terminal running so the model stays loaded.

### Terminal 2: Python application backend

Run from the project root with the virtual environment active:

```powershell
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Leave this terminal running. Restart it after editing Python code.

| Endpoint | Purpose |
| --- | --- |
| `http://127.0.0.1:8000/health` | Python service health |
| `http://127.0.0.1:8000/health/asr` | Check C++ service readiness |
| `ws://127.0.0.1:8000/ws/transcribe` | Receive PCM and return transcript segments, timings, and completion |
| `http://127.0.0.1:8080/v1/audio/transcriptions` | C++ multipart WAV transcription endpoint |

## Verify the current implementation

To open the initial file-validation UI, run this in a free terminal from the project root:

```powershell
python -m http.server 3000 --bind 127.0.0.1 --directory frontend
```

Open `http://127.0.0.1:3000` and select a prepared PCM16 WAV. With both backend services running, click **Start transcription**. The browser sends the WAV's PCM payload in paced 100 ms chunks to port 8000 and displays transcript segments and timings. **Stop** closes the session immediately and keeps any partial text; it does not finalize remaining audio. Keep the tab active during sending. No Node dependencies are required.

Browser first-text latency runs from the first audio send to the first received nonempty transcript. Browser finalization latency runs from sending `end` to receiving `complete`. The latest ASR request duration is reported by the backend and includes its HTTP round trip to the C++ service. Browser connection errors and unexpected disconnections are displayed as errors; they are not marked as completed transcriptions.

Client pacing, cancellation, and disconnect checks use a simulated WebSocket:

```powershell
node --test tests/stream-client.test.mjs
```

In a third terminal with the virtual environment active:

```powershell
python backend/check_websocket.py
```

Expected events include `ready`, `audio_received` with `audio_seconds` equal to `0.1`, a transcript event, and `complete`. The check sends silence, so its transcript is not an accuracy check. For a real paced stream, with a prepared sample and both services running:

```powershell
python backend/check_paced_stream.py
```

For protocol checks without model inference:

```powershell
python -m unittest backend.test_streaming -v
```

For transcription, supply a local `samples/english_16k.wav` file in 16 kHz mono PCM16 format:

```powershell
curl.exe --fail-with-body http://127.0.0.1:8080/v1/audio/transcriptions -F "file=@samples/english_16k.wav" -F "model=qwen3-asr" -F "response_format=json"
```

Expected response: JSON containing a `text` field. This is a whole-file service check, not a progressive streaming demo. The sample must be prepared separately; the baseline script's download fallback does not resample the original audio despite the destination filename.

## Preliminary measurements

These are single manually observed runs on the development machine, not repeated benchmarks or capacity guarantees.

| Configuration | Audio duration | Elapsed time | RTF | Timing boundary |
| --- | --- | --- | --- | --- |
| Python float32, original 48 kHz sample | 15.051 s | 107.93 s | 7.17 | Transcription after model loading |
| Python float32, converted 16 kHz sample | 15.051 s | 72.04 s | 4.79 | Transcription after model loading |
| C++ Q8 CLI, converted 16 kHz sample | 15.051 s | 11.76 s | 0.78 | Entire process, including model loading |

RTF is elapsed processing time divided by audio duration. Timing boundaries and machine conditions differ, so these rows are not a controlled speed comparison. Resampling alone cannot be credited for the change between Python runs. Matching English transcripts were observed across the tested Python and C++ runs; reference-based accuracy has not been measured. The C++ profiling table was empty, so the CLI elapsed time was measured with PowerShell `Measure-Command`.

An RTF below one for a full file does not establish streaming latency or concurrent call capacity. CPU utilization, memory peaks, first-text latency, finalization latency, and multilingual accuracy remain to be measured.

### Initial progressive-streaming observations

With 100 ms delivery chunks and four-second inference windows, a 15.05125-second sample was sent in approximately 15.06 seconds. The first observed run returned its first text after 31.89 seconds and finished 29.84 seconds after audio ended; its first ASR request took 27.99 seconds. A repeat with the services kept running returned first text after 8.01 seconds and finished 2.77 seconds after audio ended. In that repeat, three segments arrived before sending finished; ASR requests took 4.10, 3.08, 2.99, and 2.77 seconds, and maximum observed queue wait was approximately 106 ms. These observations suggest a startup or machine-state effect, but do not establish its cause or repeatable latency guarantees. Multi-stream capacity and reference-based accuracy are still unmeasured.

## Third-party code and repository contents

### Indonesian accuracy baseline

`evaluation/indonesian.json` preserves the source's published reference and the exact whole-file CLI and windowed browser outputs pasted by the user. The sample is synthetic speech from [ArboTTS](https://github.com/ARBO-TEAM/arboTTS#-audio-samples-listen-directly); its reference has not been independently checked by a fluent listener.

Run the standard-library scorer from the project root:

```powershell
python -m backend.evaluate_accuracy
python -m unittest backend.test_accuracy -v
```

Results, normalization rules, and edit details are saved in `results/indonesian_accuracy.json`. Both scores normalize case, punctuation/symbols, and Unicode. Number normalization additionally equates only `14` and `empat belas`, as declared explicitly for this sample.

| Hypothesis | Basic WER | Number-normalized WER |
| --- | --- | --- |
| C++ whole-file | 20.00% | 6.67% |
| Browser, four-second windows | 20.00% | 20.00% |

The normalized whole-file result has one substitution in 15 reference words (`medium` to `medyoeng`). The windowed result has three word edits, including the split rendering of `kilogram`. These are comparisons with a published reference on one synthetic clip, not general language-accuracy estimates. The different scores do not by themselves prove that window boundaries caused the additional errors.

### Longer progressive-demo fixtures

To generate longer clips from the existing prepared Mandarin and Indonesian WAV files:

```powershell
python -m backend.prepare_demo_audio
```

This repeats each original five times, separated by 250 ms of silence, without changing the originals. Outputs are `samples/demo_mandarin_repeated_16k.wav` (approximately 22.02 seconds) and `samples/demo_indonesian_repeated_16k.wav` (approximately 21.55 seconds). Select either file in the browser to test whether transcript segments appear before sending finishes. Their descriptions are in `evaluation/demo_audio.json`. These are deliberately repeated demo fixtures, not new independent speech recordings or additional accuracy samples. The Indonesian speech remains synthetic. Progressive browser validation of these longer fixtures is pending.

Subsequent browser runs completed with first-text/finalization times of 7.11/2.63 seconds for repeated Mandarin and 7.98/5.44 seconds for repeated Indonesian. The Indonesian transcript included unrelated English text and other errors; these runs demonstrate delivery, not reliable accuracy. A later paced Indonesian run sent audio in 21.56 seconds but failed with a full ASR queue before any transcript was received. This is retained as a performance limitation. The final short window now waits for queue space after `end`, rather than being rejected merely because the bounded queue is temporarily full. Overload during live audio reception still produces an error. Four protocol tests passed, including a slow-worker/full-queue finalization check; the updated live run remains to be checked.

### CPU, memory, latency, and load measurements

With the C++ model service and Uvicorn running, close other transcription sessions and run:

```powershell
python -m backend.benchmark --audio samples/english_16k.wav --streams 1
```

The script saves timestamped JSON under `results/`, including hardware, per-stream transcripts/errors/latencies, and approximate 0.5-second CPU/RSS samples. It performs actual paced inference and no automatic warm-up. Repeat with `--streams 2` and higher counts only after inspecting the preceding result. The default per-stream timeout is 180 seconds. Failed streams remain in the result rather than being excluded.

System CPU includes other applications. ASR/backend CPU is normalized across logical CPUs, so 100% means the whole machine. Application RSS is summed over detected server/backend processes, may count shared pages more than once, and excludes the load generator. Sampled peaks may miss brief spikes. Processes must be locally readable; the model server's actual thread count must be recorded from its launch command. Do not interpret successful completion alone as sustainable real-time capacity: inspect queue growth, first-text/finalization latency, and resource usage as well.

The post-fix repeated Indonesian diagnostic completed but had first text at 33.18 seconds and finalization at 29.71 seconds; its first ASR request took 29.26 seconds. Unrelated English output recurred in segment 2. The supplied observations are preserved in `results/indonesian_stream_diagnostic.json`; they were not instrumented CPU/memory measurements.

The recorded one- and two-stream measurements and the required 50/100/200/500/1,000-leg estimate table are explained in [capacity estimates](docs/capacity_estimates.md). Rebuild the table with `python -m backend.estimate_capacity`; machine-readable assumptions and estimates are saved in `results/capacity_estimates.json`. These are unvalidated elapsed-throughput resource budgets, not demonstrated real-time call capacity. They assume ideal scaling and CPU equivalence that still require testing.

### Sources

- Main model: [Qwen3-ASR](https://github.com/QwenLM/Qwen3-ASR), published by the Qwen team.
- C++ runtime: [predict-woo/qwen3-asr.cpp](https://github.com/predict-woo/qwen3-asr.cpp), which includes GGML as a Git submodule.
- The runtime source and its dependencies are third-party code; the Python application is maintained in `backend/`.
- Runtime source/build outputs, virtual environments, GGUF weights, local secrets, and assignment PDFs are excluded by `.gitignore`.
- Keep the assignment PDF private. Only commit sample audio when redistribution is permitted; otherwise keep `samples/` local.

The final submission will add the frontend, streaming integration, complete setup validation, benchmark/load scripts, architecture and scaling discussion, alternative-model comparison, report, and demo video.
