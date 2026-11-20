"""Protocol checks with mocked inference; no model or servers required."""

import asyncio
import threading
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from backend.main import app


class StreamingTests(unittest.TestCase):
    def test_live_overload_reports_error(self):
        entered = threading.Event()

        async def slow_model(pcm):
            entered.set()
            await asyncio.Event().wait()

        with patch("backend.streaming.WINDOW_BYTES", 3200), patch(
            "backend.streaming.MAX_PENDING_WINDOWS", 1
        ), patch("backend.streaming.transcribe_pcm", slow_model), TestClient(app) as client:
            with client.websocket_connect("/ws/transcribe") as socket:
                socket.receive_json()
                socket.send_bytes(bytes(3200))
                self.assertEqual(socket.receive_json()["type"], "audio_received")
                self.assertTrue(entered.wait(3))
                socket.send_bytes(bytes(3200))
                self.assertEqual(socket.receive_json()["type"], "audio_received")
                socket.send_bytes(bytes(3200))
                event = socket.receive_json()
                self.assertEqual(event["type"], "error")
                self.assertIn("queue is full", event["message"])

    def test_disconnect_cancels_python_worker(self):
        entered = threading.Event()
        cancelled = threading.Event()

        async def slow_model(pcm):
            entered.set()
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.set()

        with patch("backend.streaming.WINDOW_BYTES", 3200), patch(
            "backend.streaming.transcribe_pcm", slow_model
        ), TestClient(app) as client:
            with client.websocket_connect("/ws/transcribe") as socket:
                socket.receive_json()
                socket.send_bytes(bytes(3200))
                self.assertEqual(socket.receive_json()["type"], "audio_received")
                self.assertTrue(entered.wait(3))
            self.assertTrue(cancelled.wait(3))

    def test_final_remainder_waits_when_queue_is_full(self):
        calls = []

        async def recognize(pcm):
            calls.append(len(pcm))
            # Hold the first request while another window fills the queue.
            await asyncio.sleep(0.2)
            return "sample"

        with patch("backend.streaming.WINDOW_BYTES", 3200), patch(
            "backend.streaming.MAX_PENDING_WINDOWS", 1
        ), patch("backend.streaming.transcribe_pcm", recognize), TestClient(app) as client:
            with client.websocket_connect("/ws/transcribe") as socket:
                socket.receive_json()
                for size in (3200, 3200, 1600):
                    socket.send_bytes(bytes(size))
                    self.assertEqual(socket.receive_json()["type"], "audio_received")
                socket.send_text("end")
                events = [socket.receive_json() for _ in range(4)]
                self.assertEqual([event["type"] for event in events], [
                    "transcript", "transcript", "transcript", "complete"
                ])
                self.assertEqual(events[-1]["audio_seconds"], 0.25)
        self.assertEqual(calls, [3200, 3200, 1600])

    def test_transcript_before_end_and_final_remainder(self):
        calls = []

        async def recognize(pcm):
            calls.append(len(pcm))
            return "sample"

        with patch("backend.streaming.WINDOW_BYTES", 3200), patch(
            "backend.streaming.transcribe_pcm", recognize
        ), TestClient(app) as client:
            with client.websocket_connect("/ws/transcribe") as socket:
                self.assertEqual(socket.receive_json()["type"], "ready")
                socket.send_bytes(bytes(3200))
                events = [socket.receive_json(), socket.receive_json()]
                self.assertEqual({e["type"] for e in events}, {"audio_received", "transcript"})
                socket.send_bytes(bytes(1600))
                self.assertEqual(socket.receive_json()["type"], "audio_received")
                socket.send_text("end")
                segment = socket.receive_json()
                final = socket.receive_json()
                self.assertEqual(segment["audio_start_seconds"], 0.1)
                self.assertEqual(segment["audio_end_seconds"], 0.15)
                self.assertEqual(final["type"], "complete")
                self.assertEqual(final["text"], "sample sample")
                self.assertEqual(final["audio_seconds"], 0.15)
                self.assertIsNotNone(final["first_text_ms"])
        self.assertEqual(calls, [3200, 1600])

    def test_invalid_pcm(self):
        with TestClient(app) as client:
            with client.websocket_connect("/ws/transcribe") as socket:
                socket.receive_json()
                socket.send_bytes(b"x")
                self.assertEqual(socket.receive_json()["type"], "error")

    def test_model_failure_is_reported_before_end(self):
        async def fail(pcm):
            raise httpx.ConnectError("Model unavailable")

        with patch("backend.streaming.WINDOW_BYTES", 3200), patch(
            "backend.streaming.transcribe_pcm", fail
        ), TestClient(app) as client:
            with client.websocket_connect("/ws/transcribe") as socket:
                socket.receive_json()
                socket.send_bytes(bytes(3200))
                event = socket.receive_json()
                if event["type"] == "audio_received":
                    event = socket.receive_json()
                self.assertEqual(event["type"], "error")


if __name__ == "__main__":
    unittest.main()
