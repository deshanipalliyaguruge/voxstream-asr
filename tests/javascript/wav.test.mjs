import assert from 'node:assert/strict';
import { test } from 'node:test';
import { parseWav } from '../../frontend/wav.js';

function wav({ rate = 16000, channels = 1, encoding = 1, bits = 16, metadata = false } = {}) {
  const extra = metadata ? 10 : 0;
  const buffer = new ArrayBuffer(44 + extra + 3200);
  const view = new DataView(buffer);
  const tag = (offset, value) => [...value].forEach((char, i) => view.setUint8(offset + i, char.charCodeAt(0)));
  tag(0, 'RIFF'); view.setUint32(4, buffer.byteLength - 8, true); tag(8, 'WAVE');
  let offset = 12;
  if (metadata) {
    tag(offset, 'JUNK'); view.setUint32(offset + 4, 1, true);
    offset += 10; // One-byte metadata plus one padding byte.
  }
  tag(offset, 'fmt '); view.setUint32(offset + 4, 16, true);
  view.setUint16(offset + 8, encoding, true);
  view.setUint16(offset + 10, channels, true);
  view.setUint32(offset + 12, rate, true);
  view.setUint32(offset + 16, rate * channels * bits / 8, true);
  view.setUint16(offset + 20, channels * bits / 8, true);
  view.setUint16(offset + 22, bits, true);
  tag(offset + 24, 'data'); view.setUint32(offset + 28, 3200, true);
  return buffer;
}

test('accepts PCM16 and locates audio after padded metadata', () => {
  assert.deepEqual(parseWav(wav()), { offset: 44, size: 3200, duration: 0.1 });
  assert.deepEqual(parseWav(wav({ metadata: true })), { offset: 54, size: 3200, duration: 0.1 });
});

test('rejects malformed or truncated WAV', () => {
  assert.throws(() => parseWav(new ArrayBuffer(10)), /valid RIFF/);
  assert.throws(() => parseWav(wav().slice(0, 100)), /incomplete/);
  const broken = wav();
  new DataView(broken).setUint32(40, 999999, true);
  assert.throws(() => parseWav(broken), /incomplete/);
});

test('rejects unsupported sample rate, channels, encoding, and precision', () => {
  for (const config of [{ rate: 48000 }, { channels: 2 }, { encoding: 3 }, { bits: 24 }]) {
    assert.throws(() => parseWav(wav(config)), /16 kHz mono/);
  }
});

test('rejects incomplete PCM samples', () => {
  const odd = wav();
  new DataView(odd).setUint32(40, 3199, true);
  assert.throws(() => parseWav(odd), /sample layout/);
});
