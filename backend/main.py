import httpx
from fastapi import FastAPI, HTTPException, WebSocket

from backend.streaming import stream_transcription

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
    await stream_transcription(websocket)
