# Independent evaluation audio

These folders contain a fixed small subset of the Google FLEURS **test** split. They are separate from the original application demo recordings and repeated fixtures.

| Folder | FLEURS configuration | Clips | Total audio |
| --- | --- | --- | --- |
| `english/` | `en_us` | 20 | 188.60 seconds |
| `mandarin/` | `cmn_hans_cn` | 20 | 214.54 seconds |
| `indonesian/` | `id_id` | 20 | 242.22 seconds |

Each folder has `001.wav` through `020.wav`, with corresponding `001.txt` through `020.txt` reference files. WAVs are 16 kHz mono PCM16. Text files preserve the dataset-normalized transcription, including any source whitespace. Do not replace references with model-generated text.

All 60 WAV headers, audio frame counts, reference-file contents, saved SHA-256 hashes, and browser WAV-parser compatibility were verified after download. The audio occupies approximately 19.70 MiB in total. All 60 clips subsequently completed sequential inference/scoring; see [evaluation results](../../docs/evaluation_results.md). The pilot is retained separately and not double-counted.

## Provenance and selection

- Dataset: [Google FLEURS](https://huggingface.co/datasets/google/fleurs).
- Dataset revision: `70bb2e84b976b7e960aa89f1c648e09c59f894dd`.
- Split: `test` for all three languages.
- Attribution: FLEURS: Few-shot Learning Evaluation of Universal Representations of Speech; Google and dataset contributors. Authors and source details are provided in the [dataset card](https://huggingface.co/datasets/google/fleurs/blob/70bb2e84b976b7e960aa89f1c648e09c59f894dd/README.md).
- License: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), as declared by the dataset.
- Selection: first 20 eligible audio files in each pinned test archive's order, skipping repeated normalized sentences. No samples were selected or rejected based on ASR results.
- Preparation: original audio was decoded and converted to PCM16; no gain normalization, resampling, trimming, synthesis, or repetition was applied. Float-to-PCM16 conversion can round/clip samples; manifests record clipping counts.
- Limitation: this convenience subset is not random, does not guarantee distinct speakers, and is not sufficient to establish general language accuracy. Unlike the repeated demos, its 20 references per language are distinct sentences.

Detailed source IDs, archive member names, original/published normalized references, source URLs, durations, gender metadata, and source/prepared file hashes are preserved in:

- [English manifest](../../evaluation/fleurs/english.json)
- [Mandarin manifest](../../evaluation/fleurs/mandarin.json)
- [Indonesian manifest](../../evaluation/fleurs/indonesian.json)

## Reproduce

From the project root, with the virtual environment active:

```powershell
python -m scripts.setup.download_evaluation_samples --count 20
```

The script verifies completed existing files before skipping downloads. It streams only enough of each compressed test archive to obtain the selected subset and records the bytes read. Internet access is required for missing samples. Originals under `samples/` remain separate and unchanged.
