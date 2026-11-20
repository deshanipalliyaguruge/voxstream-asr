# Alternative CPU ASR: faster-whisper with CTranslate2

## Research status

This is a researched alternative, not an installed or benchmarked implementation in this submission. Qwen3-ASR remains the main and tested model. Documentation was checked on 20 November 2026.

faster-whisper runs Whisper through CTranslate2 and documents CPU INT8 inference. Its README reports CPU benchmarks, but those use a different CPU, workload, and thread count; they cannot predict results on this laptop. [Official runtime documentation](https://github.com/SYSTRAN/faster-whisper#readme)

Whisper offers multilingual `tiny`, `base`, and `small` variants with 39M, 74M, and 244M parameters respectively. Use a multilingual checkpoint, not an `.en` model. [Official model list](https://github.com/openai/whisper#available-models-and-languages)

The tokenizer lists English (`en`), Chinese (`zh`, including a Mandarin alias), and Indonesian (`id`). Language coverage alone does not establish accuracy for this assignment's samples. [Official language definitions](https://github.com/openai/whisper/blob/main/whisper/tokenizer.py)

## Comparison with the implemented solution

| Question | Qwen3-ASR prototype: observations | Alternative: expectation to test |
| --- | --- | --- |
| CPU configuration | 0.6B Q8 GGUF, C++ service, two threads | Try multilingual Whisper `base` or `small`, CPU INT8, two threads |
| CPU demand | Slow/variable initial requests; two-call contention | A smaller model may reduce computation; no local speed advantage has been measured |
| Memory | Roughly 1 GiB sampled ASR RSS; approximately 1.35 GB GGUF file | Smaller weights may help, but runtime buffers and decoding configuration also affect memory; measure RSS and commit |
| Real-time operation | Paced transport works; window latency is variable | Reuse the paced window adapter for a fair comparison; segment iteration alone does not prove live input support |
| Multilingual quality | Three languages transcribed; Indonesian substitutions and hallucinations observed | Compare the same references; a smaller model could trade accuracy for speed |
| Integration effort | Separate C++ build and GGUF conversion already completed | CPU inference is exposed through Python; it still needs streaming/session integration |

The memory/CPU expectations above are hypotheses based on model size, not benchmark findings. A lower parameter count does not guarantee lower end-to-end latency or better recognition.

CTranslate2 documents configurable CPU threading and parallel workers. Worker/thread budgets should be tested to avoid oversubscription. [Official parallelism documentation](https://opennmt.net/CTranslate2/parallel.html)

## What I would test next

1. In a separate environment, benchmark multilingual `base` and `small` with CPU INT8. Retain Qwen as the required main-model path.
2. Keep identical audio, references, pacing, and window duration. Record warm-up separately; fully consume returned segments when timing inference.
3. Compare first-text/finalization latency, WER for English/Indonesian, CER for Mandarin, sampled CPU, RSS/commit, and one/two-stream completion and queue growth.
4. Try speech detection and context-aware segmentation only as separately labeled experiments. Test silence, noise, boundary fragments, and code-switching for hallucinations.
5. Select an alternative only if sustained latency and multilingual quality meet explicit targets on the actual deployment CPU.

The alternative's README provides CPU configuration examples and notes that returned segments are lazy: processing must be consumed to measure completion. It also documents optional voice-activity filtering. These are features to investigate, not proof of a faster or more accurate solution here. [Official usage and VAD guidance](https://github.com/SYSTRAN/faster-whisper#usage)
