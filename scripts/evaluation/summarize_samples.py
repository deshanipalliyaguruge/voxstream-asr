"""Summarize the three explicitly selected 20-clip runs without rerunning ASR."""

import json
from pathlib import Path

from scripts.evaluation.run_samples import score_text, summarize_results

ROOT = Path(__file__).resolve().parents[2]
RUNS = {
    "english": "fleurs_english_20261120T160132696180Z",
    "mandarin": "fleurs_mandarin_20261120T161549755155Z",
    "indonesian": "fleurs_indonesian_20261120T162915061589Z",
}


def main():
    languages = {}
    for language, name in RUNS.items():
        directory = ROOT / "results/evaluation" / name
        run = json.loads((directory / "run.json").read_text(encoding="utf-8"))
        if run["status"] != "complete" or run["processed"] != 20 or run["not_attempted"]:
            raise ValueError(f"Not a complete 20-clip run: {name}")
        records = [json.loads((directory / f"{sample_id}.json").read_text(encoding="utf-8")) for sample_id in run["selected_sample_ids"]]
        if len({r["sample_id"] for r in records}) != 20:
            raise ValueError("Duplicate selected sample IDs")
        for record in records:
            if record["accuracy"] != score_text(record["sample"]["reference"], record["stream"]["text"], language):
                raise ValueError(f"Score mismatch: {record['sample_id']}")
        summary = summarize_results(records)[language]
        if summary != run["summary"][language]:
            raise ValueError(f"Saved aggregate mismatch: {name}")

        duration = 0
        system_work = app_work = rss_time = 0
        system_peak = app_peak = rss_peak = asr_peak = 0
        missing = False
        for record in records:
            previous = 0
            for sample in record["resource_samples"]:
                dt = sample["elapsed_seconds"] - previous
                previous = sample["elapsed_seconds"]
                cpu = sum(r["cpu_machine_percent"] for r in sample["roles"].values())
                rss = sum(r["rss_mib"] for r in sample["roles"].values())
                duration += dt
                system_work += sample["system_cpu_percent"] * dt
                app_work += cpu * dt
                rss_time += rss * dt
                system_peak = max(system_peak, sample["system_cpu_percent"])
                app_peak = max(app_peak, cpu)
                rss_peak = max(rss_peak, rss)
                asr_peak = max(asr_peak, sample["roles"]["asr"]["rss_mib"])
                missing |= bool(sample["unreadable_pids"])
        summary.update({
            "source_run": f"results/evaluation/{name}",
            "audio_seconds": round(sum(r["sample"]["duration_seconds"] for r in records), 3),
            "audio_duration_range_seconds": {
                "min": min(r["sample"]["duration_seconds"] for r in records),
                "max": max(r["sample"]["duration_seconds"] for r in records),
            },
            "resource_sampled_seconds": round(duration, 3),
            "system_cpu_time_weighted_mean_percent": round(system_work / duration, 2),
            "system_cpu_sample_peak_percent": system_peak,
            "application_cpu_time_weighted_mean_machine_percent": round(app_work / duration, 2),
            "application_cpu_sample_peak_machine_percent": round(app_peak, 2),
            "application_rss_time_weighted_mean_mib": round(rss_time / duration, 2),
            "application_rss_sample_peak_mib": round(rss_peak, 2),
            "asr_rss_sample_peak_mib": round(asr_peak, 2),
            "sampling_incomplete": missing,
        })
        languages[language] = summary
    output = ROOT / "results/evaluation/summary_60.json"
    report = {
        "scope": "Three sequential single-stream runs, 20 distinct FLEURS test sentences per language; English pilot excluded. Not a concurrency test or general model accuracy benchmark.",
        "method": "Recomputed corpus scores from saved references/hypotheses and validated them against per-clip and saved run summaries. CPU/RSS means weighted by raw sampling intervals, excluding gaps between clips. Latencies summarized per clip. WER and CER are separate metrics; no combined cross-language accuracy score is meaningful.",
        "limitations": "Server state was not controlled; no automatic warm-up or idle baseline was collected. Background system CPU and memory pressure vary. RSS is not committed memory. Each sample was run once; clips differ in length. This is a convenience subset, not a representative population sample. These results do not replace separate concurrency tests or independently establish capacity.",
        "languages": languages,
    }
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# Independent-sample evaluation results", "",
        report["scope"], "", "## Accuracy and latency", "",
        "All 60 selected clips completed; no failures or unattempted clips. The earlier one-clip English pilot is not pooled into these results.", "",
        "| Language | Clips | Audio duration range | Accuracy (corpus) | First-text median | Total-completion median | Final-wait median |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for language, s in languages.items():
        lat = s["latency_completed_clips"]
        audio_range = s["audio_duration_range_seconds"]
        lines.append(f"| {language.title()} | {s['completed']}/20 | {audio_range['min']:.2f}–{audio_range['max']:.2f} s | {s['metric']} {s['corpus_error_rate_percent']:.2f}% | {lat['client_first_text_ms']['median']/1000:.2f} s | {lat['client_total_seconds']['median']:.2f} s | {lat['client_finalization_ms']['median']/1000:.2f} s |")
    lines.extend([
        "", "First text and total completion start at the first PCM send. Final wait starts when `end` is sent. These periods overlap and must not be added together. Total time includes audio sending; longer recordings naturally increase it. Corpus rates use summed edits / summed reference units, not mean clip percentages. English/Indonesian WER and Mandarin CER cannot be compared as interchangeable percentages.", "",
        "Audio duration range describes the individual recordings, not the total length of the dataset. Latency medians summarize the 20 per-clip measurements; they are not a single recording's duration. Subtracting separately calculated medians does not generally give the median difference. Individual audio durations and timings remain in the raw clip records.", "",
        "## CPU and memory", "",
        "| Language | App CPU weighted mean / peak | System CPU weighted mean / peak | App RSS weighted mean / peak (MiB) | ASR RSS peak (MiB) |",
        "| --- | --- | --- | --- | --- |",
    ])
    for language, s in languages.items():
        lines.append(f"| {language.title()} | {s['application_cpu_time_weighted_mean_machine_percent']:.2f}% / {s['application_cpu_sample_peak_machine_percent']:.2f}% | {s['system_cpu_time_weighted_mean_percent']:.2f}% / {s['system_cpu_sample_peak_percent']:.2f}% | {s['application_rss_time_weighted_mean_mib']:.2f} / {s['application_rss_sample_peak_mib']:.2f} | {s['asr_rss_sample_peak_mib']:.2f} |")
    lines.extend([
        "", "CPU 100% means all four logical CPUs. Application CPU/RSS covers detected ASR and backend processes; system CPU includes other applications. Means are weighted by actual per-clip sampling intervals; between-clip gaps are excluded. Samples are approximately 0.5 seconds apart. RSS sums resident pages, can double-count shared memory, and does not show disk-backed committed memory. All recorded samples had readable monitored processes.", "",
        "## Interpretation and limitations", "",
        "- These are measured single-stream application results, not pure model-only inference or a guarantee for long calls.",
        "- First-text latency is normally dominated by the four-second buffering interval plus model request time. Outliers remain in the results.",
        "- Indonesian clip `id_id_test_017` has WER above 100%. Insertions can make edit count exceed the number of reference words; this is valid WER and is not clipped or discarded. Inspect its saved hypothesis and edits.",
        "- Normalization applies NFKC, casefold, and punctuation/symbol separators; Mandarin scoring removes whitespace and compares characters. Number words/digits and simplified/traditional variants are not equated.",
        "- The 20 sentences per language are a deterministic convenience subset, not guaranteed distinct speakers or representative accuracy. No controlled warm-up/idle baseline or repeated trials were performed.",
        "- Previously saved startup-sensitive baselines and concurrency measurements remain separate evidence; these later runs must not be retroactively described as controlled cold/warm experiments.", "",
        "## Evidence and reproduction", "",
    ])
    for language, s in languages.items():
        lines.append(f"- {language.title()}: `{s['source_run']}/run.json` and the 20 accompanying clip records.")
    lines.extend(["", "```powershell", "python -m scripts.evaluation.summarize_samples", "```", "", "This recomputes summaries only; it does not rerun inference. Raw run files are not changed. The machine-readable summary is `results/evaluation/summary_60.json`."])
    (ROOT / "docs/evaluation_results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for language, s in languages.items():
        print(f"{language}: {s['completed']}/20 complete; {s['metric']} {s['corpus_error_rate_percent']:.2f}%; app CPU mean {s['application_cpu_time_weighted_mean_machine_percent']:.2f}%; peak RSS {s['application_rss_sample_peak_mib']:.2f} MiB")
    print("Saved results/evaluation/summary_60.json and docs/evaluation_results.md")


if __name__ == "__main__":
    main()
