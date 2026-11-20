// Parse RIFF chunks instead of assuming every WAV has a 44-byte header.
export function parseWav(buffer) {
  const view = new DataView(buffer);
  const tag = (offset) => String.fromCharCode(...new Uint8Array(buffer, offset, 4));
  const invalid = (message) => { throw new Error(message); };
  if (buffer.byteLength < 12 || tag(0) !== 'RIFF' || tag(8) !== 'WAVE') {
    invalid('Select a valid RIFF WAV file.');
  }
  const limit = view.getUint32(4, true) + 8;
  if (limit < 12 || limit > buffer.byteLength) invalid('The WAV file is incomplete.');
  let format;
  let data;
  let offset = 12;
  while (offset < limit) {
    if (offset + 8 > limit) invalid('The WAV chunk header is incomplete.');
    const kind = tag(offset);
    const size = view.getUint32(offset + 4, true);
    const start = offset + 8;
    if (start + size > limit) invalid('The WAV audio or metadata is incomplete.');
    if (kind === 'fmt ') {
      if (size < 16 || format) invalid('Invalid or duplicate WAV format information.');
      format = {
        encoding: view.getUint16(start, true),
        channels: view.getUint16(start + 2, true),
        sampleRate: view.getUint32(start + 4, true),
        byteRate: view.getUint32(start + 8, true),
        blockAlign: view.getUint16(start + 12, true),
        bits: view.getUint16(start + 14, true),
      };
    } else if (kind === 'data') {
      if (data) invalid('Multiple WAV audio chunks are not supported.');
      data = { offset: start, size };
    }
    offset = start + size + (size % 2);
    if (offset > limit) invalid('The WAV chunk padding is incomplete.');
  }
  if (!format || !data || !data.size) invalid('The WAV must contain format information and audio.');
  if (format.encoding !== 1 || format.channels !== 1 || format.sampleRate !== 16000 || format.bits !== 16) {
    invalid('Use 16 kHz mono, 16-bit Linear PCM WAV. Convert other formats first.');
  }
  if (format.byteRate !== 32000 || format.blockAlign !== 2 || data.size % 2) {
    invalid('The WAV sample layout is invalid.');
  }
  const duration = data.size / 32000;
  if (duration > 600) invalid('Choose a recording no longer than 10 minutes.');
  return { ...data, duration };
}
