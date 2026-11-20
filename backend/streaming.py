"""Receive PCM while a separate worker transcribes bounded audio windows."""

import asyncio
import time

import httpx
from fastapi import WebSocket, WebSocketDisconnect

from backend.asr_client import transcribe_pcm

BYTES_PER_SECOND = 32000
WINDOW_BYTES = 4 * BYTES_PER_SECOND
MAX_PENDING_WINDOWS = 4
MAX_STREAM_SECONDS = 600


class StreamError(Exception):
    pass


async def stream_transcription(websocket: WebSocket):
    await websocket.accept()
    queue = asyncio.Queue(maxsize=MAX_PENDING_WINDOWS)
    send_lock = asyncio.Lock()
    received_bytes = 0
    first_audio_at = None
    end_received_at = None

    async def send(event):
        async with send_lock:
            await websocket.send_json(event)

    def enqueue(item):
        try:
            queue.put_nowait(item)
        except asyncio.QueueFull as exc:
            raise StreamError(
                "ASR cannot keep up: audio queue is full. Try fewer streams."
            ) from exc

    async def receive_audio():
        nonlocal received_bytes, first_audio_at, end_received_at
        buffer = bytearray()
        queued_bytes = 0

        async def submit(pcm, wait_for_space=False):
            nonlocal queued_bytes
            start = queued_bytes / BYTES_PER_SECOND
            queued_bytes += len(pcm)
            item = (pcm, start, queued_bytes / BYTES_PER_SECOND, time.perf_counter())
            if wait_for_space:
                await queue.put(item)
            else:
                enqueue(item)

        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                return False

            chunk = message.get("bytes")
            if chunk is not None:
                if not chunk or len(chunk) % 2 or len(chunk) > BYTES_PER_SECOND:
                    raise StreamError(
                        "Send nonempty PCM16 chunks of at most 32000 bytes, "
                        "with two bytes per sample."
                    )
                if first_audio_at is None:
                    first_audio_at = time.perf_counter()
                received_bytes += len(chunk)
                if received_bytes > MAX_STREAM_SECONDS * BYTES_PER_SECOND:
                    raise StreamError("This prototype limits each stream to 600 seconds.")
                buffer.extend(chunk)
                while len(buffer) >= WINDOW_BYTES:
                    await submit(bytes(buffer[:WINDOW_BYTES]))
                    del buffer[:WINDOW_BYTES]
                await send({
                    "type": "audio_received",
                    "received_bytes": received_bytes,
                    "audio_seconds": received_bytes / BYTES_PER_SECOND,
                })
            elif message.get("text") == "end":
                end_received_at = time.perf_counter()
                if buffer:
                    await submit(bytes(buffer), wait_for_space=True)
                # Waiting for space is safe here: all audio has already arrived.
                await queue.put(None)
                return True
            else:
                raise StreamError("Send binary PCM16 audio or the text 'end'.")

    async def transcribe_windows():
        segments = []
        segment_number = 0
        first_text_ms = None
        while True:
            item = await queue.get()
            if item is None:
                await send({
                    "type": "complete",
                    "text": " ".join(segments),
                    "audio_seconds": received_bytes / BYTES_PER_SECOND,
                    "first_text_ms": first_text_ms,
                    "finalization_ms": round(
                        (time.perf_counter() - end_received_at) * 1000, 1
                    ),
                })
                return

            pcm, start, end, queued_at = item
            started = time.perf_counter()
            text = await transcribe_pcm(pcm)
            finished = time.perf_counter()
            segment_number += 1
            if text:
                segments.append(text)
                if first_text_ms is None:
                    first_text_ms = round((finished - first_audio_at) * 1000, 1)
            await send({
                "type": "transcript",
                "segment": segment_number,
                "text": text,
                "audio_start_seconds": start,
                "audio_end_seconds": end,
                "queue_wait_ms": round((started - queued_at) * 1000, 1),
                "asr_request_ms": round((finished - started) * 1000, 1),
                "first_text_ms": first_text_ms,
            })

    tasks = []
    try:
        await send({
            "type": "ready", "sample_rate": 16000,
            "channels": 1, "sample_width": 2,
            "window_seconds": WINDOW_BYTES / BYTES_PER_SECOND,
        })
        receiver = asyncio.create_task(receive_audio())
        worker = asyncio.create_task(transcribe_windows())
        tasks = [receiver, worker]
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        if worker in done:
            worker.result()  # Propagate model failures immediately.
        if receiver in done and not receiver.result():
            return
        await asyncio.gather(*tasks)
        await websocket.close()
    except (StreamError, httpx.HTTPError, ValueError) as exc:
        detail = str(exc) if isinstance(exc, StreamError) else "ASR request failed. Check the model server."
        try:
            await send({"type": "error", "message": detail})
            await websocket.close(code=1013 if isinstance(exc, StreamError) else 1011)
        except (WebSocketDisconnect, OSError):
            pass
    except (WebSocketDisconnect, OSError):
        pass
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
