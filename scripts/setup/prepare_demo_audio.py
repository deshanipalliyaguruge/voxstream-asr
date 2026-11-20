"""Create clearly labeled repeated-audio fixtures for progressive demos."""

import json
import wave
from pathlib import Path

REPEATS = 5
GAP_SECONDS = 0.25


def main():
    fixtures = []
    # Read and validate both originals before creating output files.
    sources = []
    for language in ("mandarin", "indonesian"):
        source = Path("samples/demo") / f"{language}_16k.wav"
        with wave.open(str(source), "rb") as audio:
            if (audio.getframerate(), audio.getnchannels(), audio.getsampwidth(), audio.getcomptype()) != (16000, 1, 2, "NONE"):
                raise ValueError(f"{source}: expected 16 kHz mono PCM16 WAV")
            frames = audio.readframes(audio.getnframes())
        if not frames:
            raise ValueError(f"{source}: audio is empty")
        sources.append((language, source, frames))

    silence = bytes(int(16000 * GAP_SECONDS) * 2)
    for language, source, frames in sources:
        destination = Path("samples/demo") / f"demo_{language}_repeated_16k.wav"
        pcm = silence.join([frames] * REPEATS)
        with wave.open(str(destination), "wb") as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(16000)
            audio.writeframes(pcm)
        duration = len(pcm) / 32000
        fixtures.append({
            "language": language,
            "source": source.as_posix(),
            "output": destination.as_posix(),
            "repeats": REPEATS,
            "gap_seconds": GAP_SECONDS,
            "duration_seconds": duration,
            "purpose": "Progressive-delivery demonstration using repeated existing audio; not independent accuracy evidence.",
            "speech_type": "synthetic" if language == "indonesian" else "original Qwen demo audio, repeated",
        })
        print(f"{destination}: {duration:.2f} seconds ({REPEATS} repetitions)")

    metadata = Path("evaluation/demo_audio.json")
    metadata.parent.mkdir(parents=True, exist_ok=True)
    metadata.write_text(json.dumps(fixtures, indent=2) + "\n", encoding="utf-8")
    print(f"Fixture descriptions saved to {metadata}")


if __name__ == "__main__":
    main()
