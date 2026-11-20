# Developer guide and layout migration

## Start here

Run commands from the repository root, with `.venv` active for Python tools. Prefer `python -m scripts.<group>.<name>` so imports consistently resolve from the repository. The supported run/test commands are listed in the root [README](../README.md).

Application code remains in `backend/` and `frontend/`. Model setup, ad hoc checks, benchmarks, and offline evaluation are tools under `scripts/`. Automated tests live under `tests/`. There is no frontend package installation/build step and no new model installation is required for an existing setup.

The application entry point is unchanged:

```powershell
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

The frontend still uses `python -m http.server 3000 --bind 127.0.0.1 --directory frontend`. Ports, chunk/window sizes, inference settings, routes, and transcript behavior were not changed by layout cleanup.

## Where the earlier files went

| Previous location | Current location |
| --- | --- |
| `backend/check_model.py` | `scripts/checks/check_model.py` |
| `backend/test_transcription.py` | `scripts/checks/check_transcription.py` (manual baseline, not an automated test) |
| `backend/check_websocket.py` | `scripts/checks/check_websocket.py` |
| `backend/check_paced_stream.py` | `scripts/checks/check_paced_stream.py` |
| `backend/download_evaluation_samples.py` | `scripts/setup/download_evaluation_samples.py` |
| `backend/prepare_demo_audio.py` | `scripts/setup/prepare_demo_audio.py` |
| `backend/benchmark.py` | `scripts/benchmarks/benchmark.py` |
| `backend/evaluate_accuracy.py` | `scripts/evaluation/evaluate_accuracy.py` |
| `backend/estimate_capacity.py` | `scripts/evaluation/estimate_capacity.py` |
| `backend/test_*.py` automated tests | `tests/python/test_*.py` |
| `tests/*.test.mjs` | `tests/javascript/*.test.mjs` |
| Root-level demo WAVs under `samples/` | `samples/demo/` with original filenames |
| `results/benchmark_*.json` | `results/benchmarks/` |
| Initial other result JSON | `results/baselines/` |

`samples/evaluation/<language>/` and `evaluation/fleurs/` were retained. Dataset sample IDs, audio bytes, reference text, and sample hashes are unchanged. The download script's project-root resolution was adjusted for its new nesting.

## Evidence preservation

The 27 moved files were hash-checked immediately after moving. A local ZIP checkpoint was created under `.cleanup-backups/` before migration and is excluded from Git. No Git commit or remote push was performed by the cleanup.

Raw result JSON contents were preserved byte for byte, including historical paths captured at measurement time. For example, an old benchmark may still report `samples/english_16k.wav`; that file is now `samples/demo/english_16k.wav`. This does not change the experiment that was actually run. Current documentation and active input manifests point to the new locations. Re-running a result generator is a new write, not evidence that inference measurements were repeated.

Results folders:

- `results/baselines/`: initial synthetic-sample WER, manually supplied diagnostic observations, and provisional capacity budgets.
- `results/benchmarks/`: actual instrumented model runs; future benchmark output defaults here.
- `results/evaluation/`: independent FLEURS runs from `python -m scripts.evaluation.run_samples`; each run has a new folder. A pilot and all three 20-clip language runs completed. `python -m scripts.evaluation.summarize_samples` verifies saved scores and rebuilds the 60-clip summary without inference.

## Dependencies and third-party runtime

- `requirements.txt`: FastAPI/Uvicorn/HTTPX/WebSocket application dependencies.
- `requirements-tools.txt`: adds sample/audio processing and resource measurement packages.
- `requirements-model.txt`: optional Python Qwen baseline and GGUF-conversion packages; install CPU PyTorch first.

Direct package versions reflect the environment inspected during cleanup; no packages were installed, removed, or upgraded. A fresh-environment installation has not been verified. The existing PyTorch baseline is separate from the C++ runtime used for the application.

The checked-out C++ runtime commit is `6dcc586e5073fd6e85ee5728e75f0903d6c70c6c`; its GGML submodule is `9be313313c8ecb9488911bd64550190e3ed80f38`. To reproduce the source after cloning:

```powershell
git -C external/qwen3-asr.cpp checkout 6dcc586e5073fd6e85ee5728e75f0903d6c70c6c
git -C external/qwen3-asr.cpp submodule update --init --recursive
```

The third-party repository and model weights remain excluded from Git. Their original licenses and provenance are separate from the application code.

## Verification after cleanup

```powershell
python -m unittest discover -s tests/python -v
node --test tests/javascript/stream-client.test.mjs tests/javascript/wav.test.mjs
python -m scripts.setup.download_evaluation_samples --count 20
```

The first two commands passed 13 Python and 8 JavaScript tests after moving. The third verifies existing evaluation WAV hashes without redownloading complete sets. Live model behavior is unchanged by design; a browser smoke check should still be performed after this refactor. Existing live reliability results are documented in [reliability.md](reliability.md), not claimed as newly repeated here.

Avoid broad refactoring or dependency upgrades immediately before submission. Independent-sample WER/CER and final reproducibility/video work remain separate tasks.
