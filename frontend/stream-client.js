// Binary PCM is paced independently of incoming transcript events.
export function streamPcm(audio, { signal, onEvent, onProgress, url = 'ws://127.0.0.1:8000/ws/transcribe' }) {
  return new Promise((resolve, reject) => {
    const socket = new WebSocket(url);
    let settled = false;
    let ready = false;
    let watchdog;
    let sendTimer;
    let firstSentAt;
    let endSentAt;
    let firstTextMs = null;
    let sent = 0;

    function finish(error, result) {
      if (settled) return;
      settled = true;
      clearTimeout(watchdog);
      clearTimeout(sendTimer);
      signal?.removeEventListener('abort', abort);
      socket.onclose = null;
      socket.onerror = null;
      socket.onmessage = null;
      socket.close();
      if (error) reject(error);
      else resolve(result);
    }

    function abort() {
      finish(new DOMException('Transcription stopped.', 'AbortError'));
    }

    function resetTimeout(milliseconds = 150000) {
      clearTimeout(watchdog);
      watchdog = setTimeout(() => finish(new Error('The backend did not respond in time.')), milliseconds);
    }

    function sendNext() {
      if (settled) return;
      try {
        if (socket.readyState !== WebSocket.OPEN) throw new Error('The audio connection closed.');
        if (sent === audio.size) {
          endSentAt = performance.now();
          socket.send('end');
          onProgress(sent / 32000, true);
          return;
        }
        if (firstSentAt === undefined) firstSentAt = performance.now();
        const expected = firstSentAt + sent / 32;
        if (performance.now() - expected > 1000) {
          throw new Error('Audio sending was delayed. Keep this tab active and try again.');
        }
        if (socket.bufferedAmount > 32000) throw new Error('The connection cannot keep up with audio.');
        const length = Math.min(3200, audio.size - sent);
        socket.send(audio.buffer.slice(audio.offset + sent, audio.offset + sent + length));
        sent += length;
        onProgress(sent / 32000, false);
        if (!settled) sendTimer = setTimeout(sendNext, Math.max(0, firstSentAt + sent / 32 - performance.now()));
      } catch (error) {
        finish(error);
      }
    }

    socket.onmessage = (message) => {
      if (settled) return;
      try {
        const event = JSON.parse(message.data);
        resetTimeout();
        if (event.type === 'ready') {
          if (ready || event.sample_rate !== 16000 || event.channels !== 1 || event.sample_width !== 2) {
            throw new Error('The backend returned an unexpected audio configuration.');
          }
          ready = true;
          onEvent(event);
          sendNext();
        } else if (event.type === 'error') {
          throw new Error(event.message || 'Transcription failed.');
        } else if (event.type === 'transcript') {
          if (firstTextMs === null && event.text?.trim() && firstSentAt !== undefined) {
            firstTextMs = performance.now() - firstSentAt;
          }
          onEvent({ ...event, client_first_text_ms: firstTextMs });
        } else if (event.type === 'complete') {
          if (endSentAt === undefined) throw new Error('The backend completed before audio sending finished.');
          const completedAt = performance.now();
          const result = {
            ...event,
            client_first_text_ms: firstTextMs,
            client_finalization_ms: completedAt - endSentAt,
            client_total_ms: completedAt - firstSentAt,
          };
          onEvent(result);
          finish(null, result);
        }
      } catch (error) {
        finish(error);
      }
    };
    socket.onerror = () => finish(new Error('Cannot connect to the backend. Check that it is running on port 8000.'));
    socket.onclose = () => finish(new Error('Connection lost before transcription completed. Partial text has been kept.'));
    signal?.addEventListener('abort', abort, { once: true });
    if (signal?.aborted) abort();
    else resetTimeout(10000);
  });
}
