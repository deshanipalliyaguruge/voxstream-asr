import { parseWav } from './wav.js';
import { streamPcm } from './stream-client.js';

const fileInput = document.querySelector('#audio-file');
const status = document.querySelector('#status');
const details = document.querySelector('#audio-details');
let selection = 0;
let selectedAudio = null;
let controller = null;
const startButton = document.querySelector('#start');
const stopButton = document.querySelector('#stop');
const resetButton = document.querySelector('#reset');
const transcript = document.querySelector('#transcript');
const seconds = (ms) => ms == null ? '—' : `${(ms / 1000).toFixed(2)} s`;

const metricTips = document.querySelectorAll('.metric-tip');
const closeTips = () => metricTips.forEach(tip => { tip.dataset.open = 'false'; });
for (const tip of metricTips) {
  const show = () => { closeTips(); tip.dataset.open = 'true'; };
  tip.addEventListener('mouseenter', show);
  tip.addEventListener('focusin', show);
  tip.querySelector('button').addEventListener('click', show);
  tip.addEventListener('mouseleave', () => {
    if (!tip.contains(document.activeElement)) tip.dataset.open = 'false';
  });
  tip.addEventListener('focusout', event => {
    if (!tip.contains(event.relatedTarget)) tip.dataset.open = 'false';
  });
}
document.addEventListener('keydown', event => { if (event.key === 'Escape') closeTips(); });
document.addEventListener('pointerdown', event => {
  if (!event.target.closest('.metric-tip')) closeTips();
});

fileInput.addEventListener('change', async () => {
  const current = ++selection;
  selectedAudio = null;
  startButton.disabled = true;
  details.hidden = true;
  status.dataset.error = 'false';
  const file = fileInput.files[0];
  resetButton.disabled = !file;
  if (!file) {
    status.textContent = 'No file selected.';
    return;
  }
  status.textContent = 'Checking audio format…';
  try {
    // Ten minutes of PCM16 is 19.2 MB; allow additional WAV metadata.
    if (file.size > 24 * 1024 * 1024) throw new Error('Choose a WAV file smaller than 24 MiB.');
    const buffer = await file.arrayBuffer();
    if (current !== selection) return;
    const audio = parseWav(buffer);
    selectedAudio = { ...audio, buffer };
    document.querySelector('#file-name').textContent = file.name;
    document.querySelector('#duration').textContent = `${audio.duration.toFixed(2)} seconds`;
    details.hidden = false;
    status.textContent = 'Audio format verified.';
    startButton.disabled = false;
  } catch (error) {
    if (current !== selection) return;
    status.dataset.error = 'true';
    status.textContent = error.message;
  }
});

startButton.addEventListener('click', async () => {
  if (!selectedAudio || controller) return;
  const session = new AbortController();
  controller = session;
  startButton.disabled = true;
  stopButton.disabled = false;
  resetButton.disabled = true;
  fileInput.disabled = true;
  status.dataset.error = 'false';
  status.textContent = 'Connecting to transcription service…';
  transcript.textContent = '';
  document.querySelector('#progress').value = 0;
  document.querySelector('#progress-text').textContent = '0.00 seconds sent';
  document.querySelector('#first-text').textContent = '—';
  document.querySelector('#total-time').textContent = '—';
  document.querySelector('#finalization').textContent = '—';
  document.querySelector('#request-time').textContent = '—';
  try {
    await streamPcm(selectedAudio, {
      signal: session.signal,
      onProgress(sentSeconds, finished) {
        document.querySelector('#progress').value = sentSeconds / selectedAudio.duration;
        document.querySelector('#progress-text').textContent = `${sentSeconds.toFixed(2)} / ${selectedAudio.duration.toFixed(2)} seconds sent`;
        if (finished) status.textContent = 'Audio sent. Finishing transcription…';
      },
      onEvent(event) {
        if (event.type === 'ready') status.textContent = 'Streaming audio…';
        if (event.type === 'transcript') {
          if (event.text) transcript.textContent += `${transcript.textContent ? ' ' : ''}${event.text}`;
          document.querySelector('#first-text').textContent = seconds(event.client_first_text_ms);
          document.querySelector('#request-time').textContent = seconds(event.asr_request_ms);
        }
        if (event.type === 'complete') {
          transcript.textContent = event.text || 'No speech recognized.';
          document.querySelector('#first-text').textContent = seconds(event.client_first_text_ms);
          document.querySelector('#finalization').textContent = seconds(event.client_finalization_ms);
          document.querySelector('#total-time').textContent = seconds(event.client_total_ms);
          if (event.client_first_text_ms == null) {
            document.querySelector('#first-text').textContent = 'No speech';
          }
          status.textContent = 'Transcription complete.';
        }
      },
    });
  } catch (error) {
    document.querySelector('#total-time').textContent = '—';
    document.querySelector('#finalization').textContent = '—';
    status.dataset.error = String(error.name !== 'AbortError');
    status.textContent = error.name === 'AbortError'
      ? 'Stopped. Any transcript shown is partial.'
      : error.message;
  } finally {
    controller = null;
    startButton.disabled = !selectedAudio;
    stopButton.disabled = true;
    fileInput.disabled = false;
    resetButton.disabled = !fileInput.files.length;
  }
});

stopButton.addEventListener('click', () => controller?.abort());
resetButton.addEventListener('click', () => {
  if (controller) return;
  ++selection; // Ignore any file read still in progress.
  selectedAudio = null;
  fileInput.value = '';
  details.hidden = true;
  startButton.disabled = true;
  stopButton.disabled = true;
  resetButton.disabled = true;
  status.dataset.error = 'false';
  status.textContent = 'No file selected.';
  transcript.textContent = 'Your transcript will appear here.';
  document.querySelector('#progress').value = 0;
  document.querySelector('#progress-text').textContent = '0.00 seconds sent';
  for (const id of ['first-text', 'total-time', 'finalization', 'request-time']) {
    document.getElementById(id).textContent = '—';
  }
  closeTips();
  fileInput.focus();
});
window.addEventListener('pagehide', () => controller?.abort());
