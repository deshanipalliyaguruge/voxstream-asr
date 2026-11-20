import asyncio
import json

from websockets.asyncio.client import connect


async def main():
    async with connect("ws://127.0.0.1:8000/ws/transcribe") as websocket:
        print(json.loads(await websocket.recv()))

        # One 100 ms chunk of silence: 1600 PCM16 samples.
        await websocket.send(bytes(3200))
        print(json.loads(await websocket.recv()))

        await websocket.send("end")
        print(json.loads(await websocket.recv()))


if __name__ == "__main__":
    asyncio.run(main())