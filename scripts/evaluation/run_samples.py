"""Sequential FLEURS evaluation through the actual paced WebSocket path."""

import argparse
import asyncio
import hashlib
import json
import platform
import statistics
import wave
from datetime import datetime, timezone
from pathlib import Path

import psutil

from scripts.benchmarks.benchmark import benchmark, cpu_name, find_services
from scripts.evaluation.evaluate_accuracy import word_errors, words

ROOT = Path(__file__).resolve().parents[2]
LANGUAGES = ("english", "mandarin", "indonesian")


def score_text(reference, hypothesis, language):
    ref, hyp = words(reference), words(hypothesis)
    metric = "WER"
    if language == "mandarin":
        ref, hyp = list("".join(ref)), list("".join(hyp))
        metric = "CER"
    score = word_errors(ref, hyp)
    return {
        "metric": metric, "reference_units": score["reference_words"],
        "errors": score["errors"], "error_rate_percent": score["wer_percent"],
        "substitutions": score["substitution"], "deletions": score["deletion"],
        "insertions": score["insertion"], "edits": score["edits"],
    }


def summarize_resources(samples):
    if not samples:
        return {"sampling_incomplete": True}
    previous = 0
    weighted = {"system_cpu": 0, "application_cpu": 0, "application_rss": 0}
    app_cpu, app_rss, asr_rss = [], [], []
    for sample in samples:
        interval = max(0, sample["elapsed_seconds"] - previous)
        previous = sample["elapsed_seconds"]
        cpu = sum(r["cpu_machine_percent"] for r in sample["roles"].values())
        rss = sum(r["rss_mib"] for r in sample["roles"].values())
        weighted["system_cpu"] += interval * sample["system_cpu_percent"]
        weighted["application_cpu"] += interval * cpu
        weighted["application_rss"] += interval * rss
        app_cpu.append(cpu)
        app_rss.append(rss)
        asr_rss.append(sample["roles"]["asr"]["rss_mib"])
    def mean(key):
        return round(weighted[key] / previous, 2) if previous else None
    return {
        "sampled_seconds": previous,
        "system_cpu_mean_percent": mean("system_cpu"),
        "system_cpu_peak_percent": max(s["system_cpu_percent"] for s in samples),
        "application_cpu_mean_machine_percent": mean("application_cpu"),
        "application_cpu_peak_machine_percent": round(max(app_cpu), 2),
        "application_rss_mean_mib": mean("application_rss"),
        "application_rss_peak_mib": round(max(app_rss), 2),
        "asr_rss_peak_mib": round(max(asr_rss), 2),
        "minimum_available_ram_mib": min(s["available_ram_mib"] for s in samples),
        "sampling_incomplete": any(s["unreadable_pids"] for s in samples),
    }


def summarize_results(records):
    by_language = {}
    for language in sorted({r["language"] for r in records}):
        attempted = [r for r in records if r["language"] == language]
        success = [r for r in attempted if r["stream"]["success"]]
        denominator = sum(r["accuracy"]["reference_units"] for r in success)
        errors = sum(r["accuracy"]["errors"] for r in success)
        timings = {}
        for key in ("client_first_text_ms", "client_finalization_ms", "client_total_seconds"):
            values = [r["stream"][key] for r in success if r["stream"].get(key) is not None]
            timings[key] = {"count": len(values), "median": statistics.median(values), "min": min(values), "max": max(values)} if values else None
        by_language[language] = {
            "attempted": len(attempted), "completed": len(success),
            "failed": len(attempted) - len(success),
            "metric": "CER" if language == "mandarin" else "WER",
            "total_reference_units_scored": denominator, "total_edits": errors,
            "corpus_error_rate_percent": round(100 * errors / denominator, 2) if denominator else None,
            "accuracy_scope": "Completed clips only; failed clips are unscored and counted separately. Empty completed hypotheses are scored as deletions. No failed clip is silently dropped.",
            "latency_completed_clips": timings,
        }
    return by_language


def save(path, data):
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def load_samples(language, limit):
    selected = []
    for name in LANGUAGES if language == "all" else [language]:
        manifest_path = ROOT / "evaluation/fleurs" / f"{name}.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for sample in manifest["samples"][:limit]:
            path = (ROOT / sample["audio_file"]).resolve()
            path.relative_to(ROOT)
            if hashlib.sha256(path.read_bytes()).hexdigest() != sample["sha256_pcm16_wav"]:
                raise ValueError(f"Audio hash mismatch: {path}")
            if not words(sample["reference"]):
                raise ValueError(f"Empty reference: {sample['sample_id']}")
            with wave.open(str(path), "rb") as audio:
                if (audio.getframerate(), audio.getnchannels(), audio.getsampwidth(), audio.getcomptype()) != (16000, 1, 2, "NONE"):
                    raise ValueError(f"Expected 16 kHz mono PCM16: {path}")
                if audio.getnframes() != sample["num_samples"]:
                    raise ValueError(f"Unexpected sample count: {path}")
            selected.append((name, sample, manifest_path.relative_to(ROOT).as_posix()))
    return selected


async def run(args, selected, directory, report):
    records = []
    report["status"] = "running"
    save(directory / "run.json", report)
    for index, (language, sample, manifest_path) in enumerate(selected, 1):
        print(f"[{index}/{len(selected)}] {sample['sample_id']} · {sample['duration_seconds']:.2f}s", flush=True)
        services = find_services()
        with wave.open(str(ROOT / sample["audio_file"]), "rb") as audio:
            pcm = audio.readframes(audio.getnframes())
        streams, resource_samples = await benchmark(args, pcm, services)
        stream = streams[0]
        record = {
            "language": language, "sample_id": sample["sample_id"],
            "source_manifest": manifest_path, "sample": sample,
            "request_state": args.server_state if index == 1 else "subsequent request in this run; no automatic warm-up",
            "stream": stream,
            "accuracy": score_text(sample["reference"], stream.get("text", ""), language) if stream["success"] else None,
            "resource_summary": summarize_resources(resource_samples),
            "resource_samples": resource_samples,
            "monitored_processes": [{"pid": p.pid, "role": role} for p, role in services],
        }
        save(directory / f"{sample['sample_id']}.json", record)
        records.append(record)
        report["processed"] = len(records)
        report["summary"] = summarize_results(records)
        save(directory / "run.json", report)
        if not stream["success"]:
            # An already-running C++ request may survive cancellation. Do not
            # immediately send another clip into that potentially busy service.
            report["status"] = "stopped_after_failure"
            report["stop_reason"] = stream["error"]
            print(f"FAILED: {stream['error']}. Result saved; remaining clips not attempted.", flush=True)
            break
        score = record["accuracy"]
        print(f"  first text: {stream['client_first_text_ms']} ms; total: {stream['client_total_seconds']:.2f}s; "
              f"final wait: {stream['client_finalization_ms']} ms; {score['metric']}: {score['error_rate_percent']:.2f}%", flush=True)
        print("  resources: " + json.dumps(record["resource_summary"]), flush=True)
    else:
        report["status"] = "complete"
    report["not_attempted"] = len(selected) - len(records)
    report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
    save(directory / "run.json", report)
    print(f"Saved: {directory.relative_to(ROOT)}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--language", choices=["all", *LANGUAGES], default="english")
    parser.add_argument("--limit", type=int, default=1, help="Clips per language (1–20); defaults to one pilot clip")
    parser.add_argument("--server-state", choices=["existing-not-controlled", "first-request-after-restart", "warmed"], default="existing-not-controlled")
    parser.add_argument("--timeout", type=float, default=180)
    parser.add_argument("--url", default="ws://127.0.0.1:8000/ws/transcribe")
    args = parser.parse_args()
    if not 1 <= args.limit <= 20 or args.timeout <= 0:
        parser.error("Use --limit 1–20 and a positive timeout")
    args.streams = 1
    selected = load_samples(args.language, args.limit)
    find_services()  # Fail early if either local service is missing/unreadable.
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    directory = ROOT / "results/evaluation" / f"fleurs_{args.language}_{stamp}"
    directory.mkdir(parents=True, exist_ok=False)
    report = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "starting", "requested": len(selected), "processed": 0,
        "selected_sample_ids": [sample["sample_id"] for _, sample, _ in selected],
        "dataset_revision": "70bb2e84b976b7e960aa89f1c648e09c59f894dd",
        "hardware": {"cpu": cpu_name(), "physical_cores": psutil.cpu_count(logical=False), "logical_cpus": psutil.cpu_count(), "ram_gib": round(psutil.virtual_memory().total / 2**30, 2), "os": platform.platform()},
        "configuration": {"concurrent_streams": 1, "delivery_chunk_ms": 100, "timeout_seconds": args.timeout, "model": "Qwen3-ASR-0.6B Q8 GGUF", "runtime": "qwen3-asr.cpp CPU; record actual server launch settings separately", "initial_server_state_user_declared": args.server_state, "warmup": "No warm-up or retries performed by this script; language clips are processed sequentially in manifest order."},
        "accuracy_method": "Dataset-normalized references; NFKC, casefold, punctuation/symbols replaced by spaces. WER uses whitespace word tokens; Mandarin CER uses normalized non-whitespace characters. No number-word conversion or simplified/traditional conversion. Corpus rates use total edits / total reference units, not average clip percentages. This convenience subset is not representative population accuracy.",
        "resource_method": "Approximate 0.5-second samples across each session, including connection/sending/finalization. Means are weighted by observed sample intervals. CPU normalized across logical CPUs; system CPU includes other programs. Application memory is summed ASR/backend RSS and may double-count shared pages; not committed memory. Sampling may miss brief peaks; load generator excluded from application RSS. No separate idle baseline is collected by this pilot.",
        "timing_method": "First text: first audio send to first nonempty transcript. Total: first audio send to complete. Final wait: sending end to complete. These intervals overlap; none is model-only inference time.",
    }
    print(f"Selected {len(selected)} independent clips. No other transcription should be running.", flush=True)
    asyncio.run(run(args, selected, directory, report))


if __name__ == "__main__":
    main()
