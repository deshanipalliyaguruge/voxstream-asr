import time
import urllib.request
from pathlib import Path

import torch
from qwen_asr import Qwen3ASRModel


def main():
    audio_path = Path("samples/demo/english_16k.wav")
    audio_path.parent.mkdir(parents=True, exist_ok=True)

    if not audio_path.exists():
        print("Downloading the official English sample...", flush=True)
        urllib.request.urlretrieve(
            "https://qianwen-res.oss-cn-beijing.aliyuncs.com/"
            "Qwen3-ASR-Repo/asr_en.wav",
            audio_path,
        )

    torch.set_num_threads(2)

    print("Loading model on CPU...", flush=True)
    model = Qwen3ASRModel.from_pretrained(
        "Qwen/Qwen3-ASR-0.6B",
        device_map="cpu",
        dtype=torch.float32,
        attn_implementation="eager",
        max_inference_batch_size=1,
        max_new_tokens=128,
    )

    print("Transcribing...", flush=True)
    started = time.perf_counter()

    with torch.inference_mode():
        results = model.transcribe(
            audio=str(audio_path),
            language="English",
        )

    elapsed = time.perf_counter() - started

    print(f"\nLanguage: {results[0].language}")
    print(f"Transcript: {results[0].text}")
    print(f"Transcription time: {elapsed:.2f} seconds")


if __name__ == "__main__":
    main()