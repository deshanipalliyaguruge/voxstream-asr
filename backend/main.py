import httpx
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect

app = FastAPI(title="Tetherfi Streaming ASR Backend")

ASR_SERVER_URL = "http://127.0.0.1:8080"


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/health/asr")
async def asr_health():
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(f"{ASR_SERVER_URL}/health")
            response.raise_for_status()
            result = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(
            status_code=503,
            detail="ASR server is unavailable",
        ) from exc

    if result.get("status") != "ok":
        raise HTTPException(
            status_code=503,
            detail="ASR model is not ready",
        )

    return {"status": "ok", "asr_server": "ready"}

@app.websocket("/ws/transcribe")
async def transcribe_stream(websocket: WebSocket):
    await websocket.accept()
    received_bytes = 0

    await websocket.send_json({
        "type": "ready",
        "sample_rate": 16000,
        "channels": 1,
        "sample_width": 2,
    })

    try:
        while True:
            message = await websocket.receive()

            if message["type"] == "websocket.disconnect":
                break

            audio_chunk = message.get("bytes")

            if audio_chunk is not None:
                # PCM16 samples require two bytes per sample.
                if (
                    len(audio_chunk) == 0
                    or len(audio_chunk) % 2 != 0
                    or len(audio_chunk) > 32000
                ):
                    await websocket.send_json({
                        "type": "error",
                        "message": "Audio chunks must contain 1–1000 ms "
                                   "of complete PCM16 samples.",
                    })
                    await websocket.close(code=1008)
                    return

                received_bytes += len(audio_chunk)

                await websocket.send_json({
                    "type": "audio_received",
                    "received_bytes": received_bytes,
                    "audio_seconds": received_bytes / 32000,
                })

            elif message.get("text") == "end":
                await websocket.send_json({
                    "type": "complete",
                    "audio_seconds": received_bytes / 32000,
                })
                await websocket.close()
                return

            else:
                await websocket.send_json({
                    "type": "error",
                    "message": "Send binary PCM audio or the text 'end'.",
                })
                await websocket.close(code=1008)
                return

    except WebSocketDisconnect:
        return