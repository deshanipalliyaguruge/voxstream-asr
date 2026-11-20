# Reliability checks

## Automated results

The following checks were executed successfully on 20 November 2026:

```powershell
python -m unittest discover -s tests/python -v
node --test tests/javascript/stream-client.test.mjs tests/javascript/wav.test.mjs
```

- Latest Python verification: 16 tests passed (6 streaming/session tests, 5 initial accuracy tests, 2 benchmark-client tests, 3 independent-sample scoring/aggregation tests).
- JavaScript: 8 tests passed (4 streaming-client tests, 4 WAV-parser tests).
- `python -m pip check`: passed with "No broken requirements found." This validates installed dependency declarations, not a fresh installation.
- Model inference and WebSocket communication are simulated in these automated tests. They do not replace the separately recorded live CPU and browser demos.
- The installed Starlette TestClient emits an HTTPX deprecation warning; these tests passed despite that warning. No dependency migration was made immediately before submission.

| Behavior | Automated evidence | Live browser check |
| --- | --- | --- |
| Reject malformed/truncated WAV | Parser rejects invalid headers and chunk lengths | Pending |
| Reject unsupported WAV format | Parser rejects 48 kHz, stereo, non-PCM, and 24-bit input | Passed: user confirmed invalid-format rejection |
| Preserve correct audio payload | Pacing test excludes dummy WAV header and sends expected PCM bytes | Three-language transcription completed in user demos |
| Stop | Client abort stops sending and closes socket | Passed: user confirmed Stop and fresh-session restart; resume is not supported |
| Unexpected disconnection | Client rejects early socket closure rather than reporting success | Passed: stopping Uvicorn displayed a connection error; a fresh session worked after restart |
| Backend/model error | Backend handles a simulated ASR connection failure; client displays backend error | Passed: stopping C++ produced an ASR error; a fresh session worked after model-service restart |
| Live queue overload | Bounded queue returns explicit overload error | Actual overloaded run recorded in conversation and documentation |
| Final short window during backlog | Waits for space and completes without losing the tail | Post-fix repeated Indonesian run completed |
| Disconnect during inference | Python worker task is cancelled | C++ inference cancellation is not guaranteed |
| Accuracy scorer | Case/punctuation, number equivalence, edits, and empty-reference behavior checked | Indonesian reference comparisons saved |
| Benchmark failure reporting | Failed stream remains marked failed in result | Instrumented one/two-stream results saved |

## Manual browser checklist — record actual outcomes

1. Select `samples/demo/english.wav` (the original 48 kHz / 24-bit file). Expect a format error and a disabled Start button. Select `samples/demo/english_16k.wav` afterward; expect successful validation and Start enabled.
2. Start a prepared recording, then click Stop while sending. Expect progress to stop, partial text to remain if already received, and a stopped status. Start must become available again. An ASR request already executing in C++ may keep running; wait for it to finish before collecting performance measurements.
3. With a session running, stop Uvicorn using Ctrl+C. Expect a connection error, not a successful completion status. Restart Uvicorn and verify a new session can connect.
4. With no transcription active, stop the C++ service using Ctrl+C. Start a browser session and wait for its first window. Expect an ASR failure. Restart the C++ service with the documented command, wait for readiness, and verify recovery.

All four manual items passed according to the user's browser checks. In item 3 the browser displayed "Cannot connect to the backend. Check that it is running on port 8000." and a new session worked after recovery. In item 4 the browser displayed "ASR request failed. Check the model server." and a new session worked after model-service recovery. Stop cancels a session rather than pausing it; a subsequent Start begins from the beginning. Pause/resume is not an assignment requirement and is not implemented. Do not present automated simulations as live fault-injection results.
