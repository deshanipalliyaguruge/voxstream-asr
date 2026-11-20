import assert from 'node:assert/strict';
import { test } from 'node:test';
import { streamPcm } from '../../frontend/stream-client.js';

class FakeSocket {
  static OPEN = 1;
  static latest;
  static mode = 'success';
  readyState = 1;
  bufferedAmount = 0;
  chunks = [];

  constructor() {
    FakeSocket.latest = this;
    queueMicrotask(() => this.emit({
      type: 'ready', sample_rate: 16000, channels: 1, sample_width: 2,
    }));
  }

  emit(event) { this.onmessage?.({ data: JSON.stringify(event) }); }

  send(data) {
    if (FakeSocket.mode === 'model-error') {
      queueMicrotask(() => this.emit({ type: 'error', message: 'ASR request failed.' }));
      return;
    }
    if (FakeSocket.mode === 'disconnect') {
      queueMicrotask(() => this.onclose?.());
      return;
    }
    if (data === 'end') {
      this.endedAt = performance.now();
      queueMicrotask(() => this.emit({ type: 'complete', text: 'hello' }));
    } else {
      this.startedAt ??= performance.now();
      this.chunks.push(new Uint8Array(data));
      if (this.chunks.length === 1) queueMicrotask(() => this.emit({
        type: 'transcript', text: 'hello', asr_request_ms: 2,
      }));
    }
  }

  close() { this.readyState = 3; }
}

globalThis.WebSocket = FakeSocket;

test('sends only PCM in paced chunks, receives text, then completes', async () => {
  const buffer = new Uint8Array(6444).fill(7);
  buffer.fill(99, 0, 44); // Dummy header must not be sent.
  const events = [];
  const result = await streamPcm({ buffer: buffer.buffer, offset: 44, size: 6400 }, {
    onEvent: event => events.push(event), onProgress() {},
  });
  const socket = FakeSocket.latest;
  assert.deepEqual(socket.chunks.map(chunk => chunk.length), [3200, 3200]);
  assert.ok(socket.chunks.every(chunk => chunk.every(byte => byte === 7)));
  assert.ok(socket.endedAt - socket.startedAt >= 180);
  assert.deepEqual(events.map(event => event.type), ['ready', 'transcript', 'complete']);
  assert.equal(result.text, 'hello');
  assert.ok(result.client_first_text_ms >= 0);
  assert.ok(result.client_finalization_ms >= 0);
  assert.ok(result.client_total_ms >= 180);
  assert.ok(result.client_total_ms >= result.client_first_text_ms);
  assert.ok(result.client_total_ms >= result.client_finalization_ms);
  // This run sends 200 ms of audio before 'end', then waits for completion.
  assert.ok(result.client_total_ms - result.client_finalization_ms >= 180);
});

test('Stop cancels sending and closes the socket', async () => {
  const controller = new AbortController();
  const promise = streamPcm({ buffer: new ArrayBuffer(6400), offset: 0, size: 6400 }, {
    signal: controller.signal, onEvent() {},
    onProgress() { controller.abort(); },
  });
  await assert.rejects(promise, { name: 'AbortError' });
  assert.equal(FakeSocket.latest.readyState, 3);
  assert.equal(FakeSocket.latest.chunks.length, 1);
});

test('unexpected closure rejects instead of reporting success', async () => {
  FakeSocket.mode = 'disconnect';
  try {
    await assert.rejects(streamPcm({ buffer: new ArrayBuffer(3200), offset: 0, size: 3200 }, {
      onEvent() {}, onProgress() {},
    }), /Connection lost/);
  } finally {
    FakeSocket.mode = 'success';
  }
});

test('backend model error is surfaced and closes the client session', async () => {
  FakeSocket.mode = 'model-error';
  try {
    await assert.rejects(streamPcm({ buffer: new ArrayBuffer(3200), offset: 0, size: 3200 }, {
      onEvent() {}, onProgress() {},
    }), /ASR request failed/);
    assert.equal(FakeSocket.latest.readyState, 3);
  } finally {
    FakeSocket.mode = 'success';
  }
});
