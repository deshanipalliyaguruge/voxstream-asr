import io
import wave

import httpx

ASR_SERVER_URL = "http://127.0.0.1:8080"


async def transcribe_pcm(pcm_audio: bytes) -> str:
    """Transcribe 16 kHz mono PCM16 audio through the C++ server."""
    if not pcm_audio or len(pcm_audio) % 2:
        raise ValueError("Audio must contain complete PCM16 samples.")

    wav_buffer = io.BytesIO()

    with wave.open(wav_buffer, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(16000)
        wav_file.writeframes(pcm_audio)

    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(
            f"{ASR_SERVER_URL}/v1/audio/transcriptions",
            files={
                "file": (
                    "segment.wav",
                    wav_buffer.getvalue(),
                    "audio/wav",
                ),
            },
            data={
                "model": "qwen3-asr",
                "response_format": "json",
            },
        )
        response.raise_for_status()

    result = response.json()
    text = result.get("text")

    if not isinstance(text, str):
        raise ValueError("ASR server returned an invalid transcript.")

    return text.strip()