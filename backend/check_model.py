import time

print("Importing inference libraries...", flush=True)

import torch
from qwen_asr import Qwen3ASRModel


def main():
    torch.set_num_threads(2)
    print("Loading Qwen3-ASR-0.6B on CPU...", flush=True)
    started = time.perf_counter()

    model = Qwen3ASRModel.from_pretrained(
        "Qwen/Qwen3-ASR-0.6B",
        device_map="cpu",
        dtype=torch.float32,
        attn_implementation="eager",
        max_inference_batch_size=1,
        max_new_tokens=128,
    )

    print(f"Model loaded in {time.perf_counter() - started:.1f} seconds")
    print(f"Device: {model.device}")
    print(f"Data type: {model.dtype}")


if __name__ == "__main__":
    main()
