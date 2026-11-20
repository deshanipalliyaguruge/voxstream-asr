import { parseWav } from './wav.js';

const fileInput = document.querySelector('#audio-file');
const status = document.querySelector('#status');
const details = document.querySelector('#audio-details');
let selection = 0;

fileInput.addEventListener('change', async () => {
  const current = ++selection;
  details.hidden = true;
  status.dataset.error = 'false';
  const file = fileInput.files[0];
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
    document.querySelector('#file-name').textContent = file.name;
    document.querySelector('#duration').textContent = `${audio.duration.toFixed(2)} seconds`;
    details.hidden = false;
    status.textContent = 'Audio format verified.';
  } catch (error) {
    if (current !== selection) return;
    status.dataset.error = 'true';
    status.textContent = error.message;
  }
});
