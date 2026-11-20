# Tetherfi CPU Speech-to-Text Prototype

Work in progress: a multilingual speech-to-text application using Qwen3-ASR on CPU, with a separate Python backend and C++ inference service.

## Current status

- English transcription verified using Qwen3-ASR-0.6B with Python float32 inference and a quantized Q8 GGUF model.
- Persistent C++ HTTP transcription service verified.
- FastAPI backend and ASR connectivity health checks implemented.
- WebSocket binary audio reception and end-of-stream messages verified.
- Python PCM-to-WAV client successfully calls the C++ transcription endpoint.

The WebSocket currently acknowledges audio bytes; it does not yet call ASR. Browser UI, paced file streaming, progressive transcription, Mandarin and Indonesian demos, accuracy evaluation, resource monitoring, concurrency tests, sizing estimates, and the final report remain to be implemented. This is not yet a complete assignment submission.

## Components

```text
Implemented:
WebSocket client --> FastAPI backend (audio receipt acknowledgements)
Python ASR client --> C++ HTTP server --> Qwen3-ASR-0.6B Q8 --> transcript

Planned integration:
Browser --> WebSocket --> FastAPI audio windows --> C++ ASR service
Browser <-- transcript updates and latency <-- FastAPI
```

Each WebSocket connection represents one call leg. The initial transport format is raw 16 kHz mono signed 16-bit little-endian PCM, with 100 ms chunks (3,200 bytes). These bytes do not include a WAV header. The ASR client wraps buffered PCM in a WAV container before sending it to the model service. Transport chunk duration and ASR inference window duration are separate settings; inference windows are not implemented yet.

## Project layout

```text
backend/
  main.py                 FastAPI health routes and WebSocket transport
  asr_client.py           PCM-to-WAV HTTP transcription client
  check_model.py          Python CPU model-loading check
  test_transcription.py   Python whole-file transcription baseline
  check_websocket.py      WebSocket transport smoke check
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
python -m pip install numpy qwen-asr gguf fastapi "uvicorn[standard]" httpx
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
| `ws://127.0.0.1:8000/ws/transcribe` | Receive binary audio and acknowledge its duration |
| `http://127.0.0.1:8080/v1/audio/transcriptions` | C++ multipart WAV transcription endpoint |

## Verify the current implementation

In a third terminal with the virtual environment active:

```powershell
python backend/check_websocket.py
```

Expected events: `ready`, `audio_received` with `audio_seconds` equal to `0.1`, and `complete`. The check sends silence to verify transport, not speech recognition.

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

## Third-party code and repository contents

- Main model: [Qwen3-ASR](https://github.com/QwenLM/Qwen3-ASR), published by the Qwen team.
- C++ runtime: [predict-woo/qwen3-asr.cpp](https://github.com/predict-woo/qwen3-asr.cpp), which includes GGML as a Git submodule.
- The runtime source and its dependencies are third-party code; the Python application is maintained in `backend/`.
- Runtime source/build outputs, virtual environments, GGUF weights, local secrets, and assignment PDFs are excluded by `.gitignore`.
- Keep the assignment PDF private. Only commit sample audio when redistribution is permitted; otherwise keep `samples/` local.

The final submission will add the frontend, streaming integration, complete setup validation, benchmark/load scripts, architecture and scaling discussion, alternative-model comparison, report, and demo video.
