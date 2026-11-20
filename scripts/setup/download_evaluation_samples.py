"""Download distinct FLEURS test utterances without extracting whole archives."""

import argparse
import csv
import hashlib
import io
import json
import tarfile
import unicodedata
import urllib.request
import wave
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[2]
REVISION = "70bb2e84b976b7e960aa89f1c648e09c59f894dd"
CONFIGS = {"english": "en_us", "mandarin": "cmn_hans_cn", "indonesian": "id_id"}
BASE = f"https://huggingface.co/datasets/google/fleurs/resolve/{REVISION}/data"


def open_url(url):
    return urllib.request.urlopen(
        urllib.request.Request(url, headers={"User-Agent": "Tetherfi-ASR-evaluation/1.0"}),
        timeout=90,
    )


def sentence_key(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def save_json(path, value):
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def verify_sample(record):
    path = ROOT / record["audio_file"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != record["sha256_pcm16_wav"]:
        raise ValueError(f"Existing sample changed: {path}")
    with wave.open(str(path), "rb") as audio:
        if (audio.getframerate(), audio.getnchannels(), audio.getsampwidth(), audio.getcomptype()) != (16000, 1, 2, "NONE"):
            raise ValueError(f"Invalid prepared WAV: {path}")
        if audio.getnframes() != record["num_samples"]:
            raise ValueError(f"Sample count changed: {path}")


class CountingReader:
    def __init__(self, response):
        self.response = response
        self.bytes_read = 0

    def read(self, size=-1):
        data = self.response.read(size)
        self.bytes_read += len(data)
        return data


def download_language(language, count):
    config = CONFIGS[language]
    directory = ROOT / "samples" / "evaluation" / language
    directory.mkdir(parents=True, exist_ok=True)
    manifests = ROOT / "evaluation" / "fleurs"
    manifests.mkdir(parents=True, exist_ok=True)
    manifest_path = manifests / f"{language}.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest["dataset_revision"] != REVISION or manifest["config"] != config:
            raise ValueError(f"Conflicting manifest: {manifest_path}")
        for record in manifest["samples"]:
            verify_sample(record)
    else:
        manifest = {
            "dataset": "google/fleurs",
            "dataset_url": "https://huggingface.co/datasets/google/fleurs",
            "dataset_revision": REVISION,
            "license": "CC-BY-4.0",
            "attribution": "FLEURS: Few-shot Learning Evaluation of Universal Representations of Speech; Google and dataset contributors. See dataset card for authors and provenance.",
            "language": language,
            "config": config,
            "split": "test",
            "selection": "First eligible audio files in the pinned test archive order, keeping one recording per distinct normalized transcription. No selection based on ASR output. This is a small convenience subset, not a random representative sample; speaker diversity is not guaranteed.",
            "preparation": "Decode original audio; require 16 kHz mono; save PCM16 WAV without resampling, gain normalization, repetition, or trimming. Both raw and dataset-normalized references are preserved. Quantization to PCM16 may round/clip source sample values; clipped sample count is recorded.",
            "samples": [],
        }
    manifest["requested_count"] = count
    records = manifest["samples"]
    if len(records) >= count:
        print(f"{language}: {len(records)} existing samples verified; nothing to download.", flush=True)
        return

    metadata_url = f"{BASE}/{config}/test.tsv"
    print(f"{language}: reading reference metadata...", flush=True)
    with open_url(metadata_url) as response:
        metadata_bytes = response.read()
    manifest["metadata_url"] = metadata_url
    manifest["metadata_sha256"] = hashlib.sha256(metadata_bytes).hexdigest()
    metadata = {}
    for row in csv.reader(io.StringIO(metadata_bytes.decode("utf-8")), delimiter="\t", quoting=csv.QUOTE_NONE):
        if len(row) < 7:
            raise ValueError(f"Unexpected FLEURS TSV format in {config}")
        metadata[row[1]] = {
            "source_id": row[0], "source_filename": row[1],
            "raw_reference": row[2], "reference": row[3],
            "source_num_samples": int(row[5]), "speaker_gender": row[6],
        }
    used = {sentence_key(r["reference"]) for r in records}
    archive_url = f"{BASE}/{config}/audio/test.tar.gz"
    manifest["archive_url"] = archive_url
    save_json(manifest_path, manifest)
    with open_url(archive_url) as response:
        reader = CountingReader(response)
        with tarfile.open(fileobj=reader, mode="r|gz") as archive:
            for member in archive:
                if not member.isfile():
                    continue
                name = Path(member.name).name
                entry = metadata.get(name)
                if entry is None:
                    continue
                key = sentence_key(entry["reference"])
                if not key or key in used:
                    continue
                if member.size > 16 * 1024 * 1024:
                    raise ValueError(f"Unexpected large audio member: {name}")
                # Read only the selected member; never extract archive paths.
                file = archive.extractfile(member)
                if file is None:
                    raise ValueError(f"Cannot read {name}")
                with file:
                    source_bytes = file.read()
                audio, rate = sf.read(io.BytesIO(source_bytes), dtype="float32", always_2d=True)
                if rate != 16000 or audio.shape[1] != 1 or not 0 < len(audio) <= 600 * 16000:
                    raise ValueError(f"Unexpected FLEURS audio format: {name}")
                if len(audio) != entry["source_num_samples"] or not np.isfinite(audio).all():
                    raise ValueError(f"Invalid FLEURS sample data: {name}")
                stem = f"{len(records) + 1:03d}"
                destination = directory / f"{stem}.wav"
                reference_path = directory / f"{stem}.txt"
                if destination.exists() or reference_path.exists():
                    raise ValueError(f"Untracked output already exists: {destination}; inspect it before retrying")
                sf.write(str(destination), audio, rate, subtype="PCM_16")
                reference_path.write_text(entry["reference"] + "\n", encoding="utf-8")
                record = {
                    "sample_id": f"{config}_test_{stem}", **entry,
                    "archive_member": member.name,
                    "audio_file": destination.relative_to(ROOT).as_posix(),
                    "reference_file": reference_path.relative_to(ROOT).as_posix(),
                    "duration_seconds": len(audio) / rate,
                    "sample_rate": rate, "channels": 1, "subtype": "PCM_16",
                    "num_samples": len(audio),
                    "clipped_source_samples": int(((audio < -1) | (audio > 32767 / 32768)).sum()),
                    "sha256_source_audio": hashlib.sha256(source_bytes).hexdigest(),
                    "sha256_pcm16_wav": hashlib.sha256(destination.read_bytes()).hexdigest(),
                }
                verify_sample(record)
                records.append(record)
                used.add(key)
                manifest["complete"] = len(records) >= count
                save_json(manifest_path, manifest)
                print(f"{language}: {len(records)}/{count} · {record['duration_seconds']:.2f}s · {destination.name}", flush=True)
                if len(records) >= count:
                    break
        manifest["compressed_bytes_read_this_attempt"] = reader.bytes_read
    if len(records) < count:
        raise RuntimeError(f"Only found {len(records)} eligible unique sentences for {language}")
    save_json(manifest_path, manifest)
    print(f"{language}: complete; streamed {reader.bytes_read / 2**20:.1f} MiB of archive data.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--language", choices=["all", *CONFIGS], default="all")
    parser.add_argument("--count", type=int, default=20)
    args = parser.parse_args()
    if not 1 <= args.count <= 100:
        parser.error("Choose 1–100 clips per language")
    for language in CONFIGS if args.language == "all" else [args.language]:
        download_language(language, args.count)


if __name__ == "__main__":
    main()
