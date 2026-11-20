# Tetherfi CPU Speech-to-Text

A local multilingual speech-to-text prototype using **Qwen3-ASR on CPU**. A browser sends WAV audio progressively to a separate FastAPI backend, which returns transcript windows from a persistent C++ model service.

English, Mandarin, and Indonesian browser demos work. Recognition errors and variable latency remain, including Indonesian hallucinations. Completed connections do not establish sustainable real-time capacity. See the [report](docs/report.md) for measurements and limitations.

## Repository map

| Location | Purpose |
| --- | --- |
| `backend/` | Application only: API, streaming sessions, ASR HTTP client |
| `frontend/` | Browser UI, WAV validation, paced WebSocket client |
| `scripts/setup/` | Download evaluation samples and prepare repeated demo fixtures |
| `scripts/checks/` | Manual model/API/transport checks and Python baseline |
| `scripts/benchmarks/` | Actual inference load with CPU/RSS/latency capture |
| `scripts/evaluation/` | Accuracy scoring and provisional sizing calculations |
| `tests/python/`, `tests/javascript/` | Automated tests using simulated inference where appropriate |
| `samples/demo/` | Original demo audio and explicitly repeated fixtures |
| `samples/evaluation/` | FLEURS: 20 distinct reference sentences per language, paired WAV/TXT files |
| `evaluation/` | Active reference inputs, dataset manifests, and provenance |
| `results/baselines/` | Initial accuracy, diagnostic, and provisional sizing evidence |
| `results/benchmarks/` | Instrumented one/two-call measurements and future benchmark runs |
| `results/evaluation/` | Reserved for the independent-sample evaluation outputs |
| `docs/` | Architecture, report, research, sizing, reliability, and cleanup notes |
| `external/` | Downloaded third-party C++ source/builds; Git ignored |
| `models/` | Local GGUF weights; Git ignored |

## Run locally

Run all commands from the **repository root**. Existing setups do not need to reinstall dependencies after the folder cleanup.

Prerequisites: Windows x64, Python 3.12, and the built C++ service with `models/qwen3-asr-0.6b-q8_0.gguf`. Fresh build instructions follow below.

### Terminal 1: persistent model service

```powershell
.\external\qwen3-asr.cpp\build\Release\qwen3-asr-server.exe -m models/qwen3-asr-0.6b-q8_0.gguf --host 127.0.0.1 --port 8080 -t 2 --max-tokens 128 --max-upload-mb 10
```

### Terminal 2: Python backend

```powershell
.\.venv\Scripts\Activate.ps1
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

### Terminal 3: browser frontend

```powershell
python -m http.server 3000 --bind 127.0.0.1 --directory frontend
```

Open **http://127.0.0.1:3000**, choose `samples/demo/english_16k.wav`, and click Start. Keep the tab active. Stop cancels; a subsequent Start begins from the beginning. Transcription already executing in C++ may continue after a client cancels.

The UI shows **Time to first text**, **Total time to final transcript** (from first audio send), and **Extra wait after audio ends** (finalization). These intervals overlap and must not be added together. Latest ASR request duration is available under **Processing details**. Completed timings are not reported for cancelled or failed sessions.

Health checks: `http://127.0.0.1:8000/health` and `http://127.0.0.1:8000/health/asr`. Model HTTP endpoint: `POST http://127.0.0.1:8080/v1/audio/transcriptions`. Application WebSocket: `ws://127.0.0.1:8000/ws/transcribe`.

## Fresh Python setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

For sample preparation, benchmarks, and tests:

```powershell
python -m pip install -r requirements-tools.txt
```

These direct dependency versions were captured from the working environment during cleanup. They are not a complete transitive lock file, and installation in a fresh environment has not yet been verified. No installed dependency was changed during cleanup.

## Build C++ inference and prepare weights

Use **Developer PowerShell for VS 2022** with C++ tools and CMake. Select the x64 environment (adjust the Visual Studio path if necessary):

```powershell
& "C:\Program Files\Microsoft Visual Studio\2022\Community\Common7\Tools\Launch-VsDevShell.ps1" -Arch amd64 -HostArch amd64 -SkipAutomaticLocation
git clone --recursive https://github.com/predict-woo/qwen3-asr.cpp.git external/qwen3-asr.cpp
git -C external/qwen3-asr.cpp checkout 6dcc586e5073fd6e85ee5728e75f0903d6c70c6c
git -C external/qwen3-asr.cpp submodule update --init --recursive
cmake -S external/qwen3-asr.cpp -B external/qwen3-asr.cpp/build -G "Visual Studio 17 2022" -A x64 -DGGML_CUDA=OFF -DGGML_VULKAN=OFF -DGGML_METAL=OFF -DQWEN3_ASR_TEST=OFF
cmake --build external/qwen3-asr.cpp/build --config Release --target qwen3-asr-cli qwen3-asr-server --parallel 2
```

See [development notes](docs/development.md) for the runtime revision used in this checkout. For optional Python-baseline/GGUF-converter dependencies, activate `.venv` and install CPU PyTorch before the model tools:

```powershell
python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements-model.txt
python -m scripts.checks.check_model
```

The model check downloads Qwen3-ASR-0.6B and loads it in float32. It can exhaust memory on this laptop if other applications are running. This baseline is optional for runtime use when converted GGUF weights already exist. Convert the cached checkpoint:

```powershell
$modelSnapshot = python -c "from huggingface_hub import snapshot_download; print(snapshot_download('Qwen/Qwen3-ASR-0.6B', local_files_only=True))"
New-Item -ItemType Directory -Force models
python external/qwen3-asr.cpp/scripts/convert_hf_to_gguf.py --input "$modelSnapshot" --output models/qwen3-asr-0.6b-q8_0.gguf --type q8_0
```

## Tests and manual checks

Automated checks do not require a running model or backend:

```powershell
python -m unittest discover -s tests/python -v
node --test tests/javascript/stream-client.test.mjs tests/javascript/wav.test.mjs
```

With the services running, manual transport checks are:

```powershell
python -m scripts.checks.check_websocket
python -m scripts.checks.check_paced_stream
```

The short WebSocket check sends silence; it is not an accuracy test. The paced check currently uses the repeated Indonesian demo. Test behavior and observed recovery are documented in [reliability checks](docs/reliability.md).

## Samples, benchmarks, and evaluation

Evaluation files are already downloaded locally. To reproduce the fixed subset:

```powershell
python -m scripts.setup.download_evaluation_samples --count 20
```

See [sample provenance](samples/evaluation/README.md). Each language has 20 WAV files and paired reference TXT files; manifests under `evaluation/fleurs/` preserve revision, selection rule, source IDs, references, and hashes. All 60 clips have now been evaluated successfully. The [measured summary](docs/evaluation_results.md) reports English WER 10.00%, Mandarin CER 12.59%, and Indonesian WER 23.43%, plus latency, CPU/RSS, and limitations. These are separate single-stream language runs; they are not a concurrency test.

Start with one live pilot, with both backend services running and no other transcription active:

```powershell
python -m scripts.evaluation.run_samples --language english --limit 1
```

The runner uses paced WebSocket audio, captures first-text/total/finalization latency and approximate CPU/RSS, and scores WER (English/Indonesian) or CER (Mandarin). It saves a unique run folder under `results/evaluation/`, including per-clip references, hypotheses, segment events, resource samples, provenance, and an updated `run.json` summary. No model warm-up is automatic; the initial server state is explicitly uncontrolled by default. Basic number formatting differences are not normalized away. Corpus scores use total edits divided by total reference units, with failed/unattempted clips reported separately.

After inspecting a successful pilot, `--limit 20` selects the first 20 manifest clips in one language; `--language all --limit 20` selects all 60. They run one at a time, not concurrently. A stream failure is saved and stops the batch to avoid sending more work to a potentially still-busy model process. Results are written after every clip; previous run folders are not overwritten. The concurrency test remains a separate benchmark.

To recreate repeated demo fixtures from existing prepared Mandarin/Indonesian demo WAVs:

```powershell
python -m scripts.setup.prepare_demo_audio
```

To measure actual one/two-stream inference (run separately with no competing transcription):

```powershell
python -m scripts.benchmarks.benchmark --audio samples/demo/english_16k.wav --streams 1
python -m scripts.benchmarks.benchmark --audio samples/demo/english_16k.wav --streams 2
```

New benchmark JSON files go to `results/benchmarks/`. Measurements include hardware, per-call events/errors, client latency, and approximately 0.5-second system/application CPU and RSS samples. Warm-up is not automatic; record server state and launch settings.

Initial Indonesian accuracy and provisional sizing can be regenerated with:

```powershell
python -m scripts.evaluation.evaluate_accuracy
python -m scripts.evaluation.estimate_capacity
```

The Indonesian scorer evaluates one synthetic clip, not the new FLEURS subset. The sizing table extrapolates poor observed throughput with unvalidated assumptions; it is not proven real-time capacity or an infrastructure recommendation.

## Evidence and submission documents

- [Project report](docs/report.md): hardware, approach, measurements, errors, and conclusions.
- [Architecture](docs/architecture.md): current/scaling diagrams and decisions.
- [Capacity estimates](docs/capacity_estimates.md): required 50–1,000-call table and formulas.
- [Alternative ASR](docs/alternative_asr.md): researched faster-whisper/CTranslate2 comparison; not locally benchmarked.
- [Reliability](docs/reliability.md): automated and user-run browser checks.
- [Independent-sample results](docs/evaluation_results.md): 60-clip accuracy, latency, CPU, and RSS summary.
- [Concurrency results](docs/concurrency_results.md): one/two-stream comparison using a FLEURS clip.
- [Submission checklist](docs/submission_checklist.md): requirement evidence, remaining candidate actions, and video outline.
- [Development/cleanup notes](docs/development.md): current commands and old-path migration.

Raw result JSON was moved without changing its contents, so captured historical paths may refer to the old layout. Active sample manifests and documentation use current paths. Initial one/two-stream runs completed but did not demonstrate sustainable real-time capacity. The independent 60-clip evaluation is complete; a fresh-install review and the candidate's personal explanation/demo video remain outstanding.

Third-party sources: [Qwen3-ASR](https://github.com/QwenLM/Qwen3-ASR), [qwen3-asr.cpp](https://github.com/predict-woo/qwen3-asr.cpp), and [FLEURS](https://huggingface.co/datasets/google/fleurs). Model weights, third-party source/builds, virtual environments, local backup checkpoints, secrets, and assignment PDFs are excluded by `.gitignore`. Preserve dataset attribution when sharing evaluation samples.
