import asyncio
import json
import unittest
from unittest.mock import patch

from scripts.benchmarks.benchmark import run_stream


class FakeConnection:
    def __init__(self, fail=False):
        self.fail = fail
        self.events = asyncio.Queue()
        self.received = bytearray()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def recv(self):
        return json.dumps({"type": "ready", "sample_rate": 16000})

    async def send(self, data):
        if data == "end":
            await self.events.put({"type": "complete", "text": "hello"})
        elif self.fail:
            await self.events.put({"type": "error", "message": "Model failed"})
        else:
            self.received.extend(data)
            await self.events.put({"type": "transcript", "text": "hello"})

    def __aiter__(self):
        return self

    async def __anext__(self):
        return json.dumps(await self.events.get())


class BenchmarkTests(unittest.IsolatedAsyncioTestCase):
    async def test_records_completion_and_client_latencies(self):
        connection = FakeConnection()
        with patch("scripts.benchmarks.benchmark.connect", return_value=connection):
            result = await run_stream(1, bytes(640), "ws://test", 1)
        self.assertTrue(result["success"])
        self.assertEqual(len(connection.received), 640)
        self.assertIsNotNone(result["client_first_text_ms"])
        self.assertGreaterEqual(result["sending_seconds"], 0.019)
        self.assertEqual(result["events"][-1]["type"], "complete")

    async def test_failure_is_recorded_without_success(self):
        with patch("scripts.benchmarks.benchmark.connect", return_value=FakeConnection(fail=True)):
            result = await run_stream(1, bytes(640), "ws://test", 1)
        self.assertFalse(result["success"])
        self.assertIn("Model failed", result["error"])
        self.assertEqual(result["events"][-1]["type"], "error")


if __name__ == "__main__":
    unittest.main()
