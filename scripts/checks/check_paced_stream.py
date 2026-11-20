import asyncio
import json
import time
import wave

from websockets.asyncio.client import connect

AUDIO_PATH = "samples/demo/demo_indonesian_repeated_16k.wav"
CHUNK_SAMPLES = 1600  # 100 ms at 16 kHz.


async def send_audio(websocket, audio):
    started = time.perf_counter()
    sent_samples = 0

    while True:
        chunk = audio.readframes(CHUNK_SAMPLES)
        if not chunk:
            break

        await websocket.send(chunk)
        sent_samples += len(chunk) // 2

        # Schedule against total audio time to avoid accumulating sleep drift.
        target_time = started + sent_samples / 16000
        await asyncio.sleep(max(0, target_time - time.perf_counter()))

    await websocket.send("end")
    print(f"Sending finished in {time.perf_counter() - started:.2f} seconds")


async def receive_results(websocket):
    async for message in websocket:
        event = json.loads(message)

        if event["type"] == "audio_received":
            continue

        print(event)

        if event["type"] == "error":
            raise RuntimeError(event["message"])

        if event["type"] == "complete":
            return

    raise RuntimeError("Connection closed before completion")


async def main():
    with wave.open(AUDIO_PATH, "rb") as audio:
        if (
            audio.getframerate() != 16000
            or audio.getnchannels() != 1
            or audio.getsampwidth() != 2
            or audio.getcomptype() != "NONE"
        ):
            raise ValueError("Expected 16 kHz mono PCM16 WAV")

        print(f"Audio duration: {audio.getnframes() / 16000:.2f} seconds")

        async with connect(
            "ws://127.0.0.1:8000/ws/transcribe"
        ) as websocket:
            ready = json.loads(await websocket.recv())

            if ready.get("type") != "ready":
                raise RuntimeError(f"Unexpected initial response: {ready}")

            print(ready)

            sender = asyncio.create_task(send_audio(websocket, audio))
            receiver = asyncio.create_task(receive_results(websocket))

            try:
                await asyncio.gather(sender, receiver)
            finally:
                sender.cancel()
                receiver.cancel()
                await asyncio.gather(
                    sender, receiver, return_exceptions=True
                )


if __name__ == "__main__":
    asyncio.run(main())