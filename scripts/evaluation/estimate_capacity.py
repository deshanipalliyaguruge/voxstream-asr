"""Generate explicitly provisional capacity budgets from measured run duration."""

import json
import math
from pathlib import Path

INPUTS = [
    Path("results/benchmarks/benchmark_1streams_20261120T114954283360Z.json"),
    Path("results/benchmarks/benchmark_2streams_20261120T115421062245Z.json"),
    Path("results/benchmarks/benchmark_1streams_20261120T165330192202Z.json"),
    Path("results/benchmarks/benchmark_2streams_20261120T165753832720Z.json"),
]
SERVER_VCPU = 8
SERVER_RAM_GIB = 16
TARGET_UTILIZATION = 0.70


def main():
    baselines = []
    for path in INPUTS:
        run = json.loads(path.read_text(encoding="utf-8"))
        streams = run["streams"]
        if not streams or not all(s["success"] for s in streams):
            raise ValueError(f"{path}: sizing input requires all streams to have completed")
        audio_seconds = run["configuration"]["audio_seconds"] * len(streams)
        elapsed_seconds = max(s["client_total_seconds"] for s in streams)
        # Treat the entire reference machine as occupied throughout the run.
        # This is an elapsed-throughput budget, NOT measured CPU-seconds.
        budget = run["hardware"]["logical_cpus"] * elapsed_seconds / audio_seconds
        baselines.append({
            "source": path.as_posix(),
            "streams": len(streams),
            "audio_file": run["configuration"]["audio"],
            "audio_seconds_per_stream": run["configuration"]["audio_seconds"],
            "aggregate_audio_seconds": audio_seconds,
            "run_elapsed_seconds": elapsed_seconds,
            "reference_logical_cpus": run["hardware"]["logical_cpus"],
            "aggregate_audio_seconds_per_wall_second": audio_seconds / elapsed_seconds,
            "vcpu_budget_per_continuous_leg": budget,
            "system_cpu_mean_percent": run["summary"]["system_cpu_sample_mean_percent"],
            "system_cpu_peak_percent": run["summary"]["system_cpu_sample_peak_percent"],
            "application_peak_rss_mib": run["summary"]["application_rss_sample_peak_mib"],
        })

    conservative_budget = max(b["vcpu_budget_per_continuous_leg"] for b in baselines)
    rows = []
    for calls in (50, 100, 200, 500, 1000):
        servers = math.ceil(calls * conservative_budget / (SERVER_VCPU * TARGET_UTILIZATION))
        rows.append({
            "call_legs": calls,
            "estimated_vcpu": servers * SERVER_VCPU,
            "estimated_ram_gib": servers * SERVER_RAM_GIB,
            "estimated_servers": servers,
            "status": "unvalidated throughput-budget scenario; not demonstrated real-time capacity",
        })
    report = {
        "measurement_vs_estimate": "Only the source 1/2-stream runs were measured. Every large-call row is an estimate.",
        "baselines": baselines,
        "scenario": {
            "vcpu_per_server": SERVER_VCPU,
            "ram_gib_per_server": SERVER_RAM_GIB,
            "target_utilization": TARGET_UTILIZATION,
            "selected_vcpu_budget_per_leg": conservative_budget,
            "selection": "Largest elapsed-throughput budget among all four measured runs (original demo and independent FLEURS one/two-stream pairs), including slow initial requests and finalization. Server states were uncontrolled; this is a scenario, not a fitted capacity model.",
            "formula": "ceil(call_legs * selected_budget / (vcpu_per_server * target_utilization)); RAM and vCPU are server count times server allocation.",
            "assumptions": [
                "Future vCPUs have the same effective performance as logical CPUs on the reference laptop; not verified on server hardware.",
                "Throughput scales linearly with allocated CPU using a future parallel worker design; not verified by this prototype.",
                "Every call continuously sends speech; no silence/activity discount is applied.",
                "Server RAM is a planning allocation of 16 GiB, not a measured RAM requirement. Each server would initially run at most four isolated two-thread model workers; approximately 1 GiB observed RSS per model process does not establish committed-memory needs.",
                "Thirty percent headroom is reserved. No extra server is included for failover, redundancy, traffic spikes, or observability infrastructure.",
                "This elapsed-throughput method charges the whole machine during stalls; it is not measured inference CPU work and may materially overestimate CPU budgets.",
                "Additional aggregate throughput does not shorten a single serial request. These server counts cannot guarantee first-text or finalization latency.",
            ],
        },
        "estimates": rows,
        "capacity_conclusion": "Two short streams completed, but the instrumented runs did not demonstrate sustainable real-time capacity at either one or two streams. Do not describe the two-stream completion result as two supported real-time calls.",
    }
    output = Path("results/evaluation/capacity_estimates.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Capacity and sizing estimates", "",
        "## Measured evidence", "",
        report["capacity_conclusion"], "",
        "Reference hardware: Intel Core i3-1005G1, 2 physical cores / 4 logical CPUs, 7.75 GiB RAM, Windows 11. Runtime: qwen3-asr.cpp CPU with Qwen3-ASR-0.6B Q8; the server was launched with two inference threads. The first pair used the original 15.05125-second English demo; the later pair used the 10.56-second independent FLEURS English clip. Both pairs used paced 100 ms chunks and four-second inference windows. Existing server state was preserved, with no automatic warm-up. Different pairs are not a controlled cold/warm comparison.", "",
        "| Clip duration (s) | Streams | Aggregate audio (s) | Run duration (s) | Mean system CPU | Peak system CPU | Peak app RSS (MiB) |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for b in baselines:
        lines.append(f"| {b['audio_seconds_per_stream']:.2f} | {b['streams']} | {b['aggregate_audio_seconds']:.2f} | {b['run_elapsed_seconds']:.2f} | {b['system_cpu_mean_percent']:.1f}% | {b['system_cpu_peak_percent']:.1f}% | {b['application_peak_rss_mib']:.1f} |")
    lines.extend([
        "", "Run duration is the longest client completion time among simultaneously started streams, measured from first audio send through completion. This is end-to-end elapsed time, not model RTF or pure inference time. System CPU includes other applications. RSS is sampled process resident memory, may double-count shared pages, and is not committed memory. Approximately stable RSS between one and two streams is consistent with reuse of one model service; per-call memory cannot be reliably inferred from two rounded peaks.", "",
        "## Provisional throughput-budget scenario", "",
        "Every value below is an estimate, not a tested configuration or a purchase recommendation. This scenario translates observed elapsed throughput into a deliberately conservative resource budget. It does not establish latency feasibility.", "",
        "For each measured run:", "",
        "```text",
        "aggregate audio = audio duration per stream × completed streams",
        "CPU budget per continuous leg = reference logical CPUs × run elapsed / aggregate audio",
        "```", "",
    ])
    for b in baselines:
        lines.append(f"- {b['audio_seconds_per_stream']:.2f}s clip, {b['streams']}-stream observation: 4 × {b['run_elapsed_seconds']:.3f} / {b['aggregate_audio_seconds']:.5f} = {b['vcpu_budget_per_continuous_leg']:.3f} reference CPU equivalents per continuous leg.")
    lines.extend([
        "", f"Use the largest budget across all four observations, {conservative_budget:.3f}, and assume an 8-vCPU / 16-GiB server with 70% target utilization. The earlier slower run remains the largest budget, so adding the newer measurements does not change the estimate table:", "",
        "```text", "servers = ceil(call legs × CPU budget / (8 × 0.70))",
        "estimated vCPU = servers × 8", "estimated RAM = servers × 16 GiB", "```", "",
        "| Call legs | Estimated vCPU | Estimated RAM (GiB) | Estimated servers | Reason / assumption |",
        "| --- | --- | --- | --- | --- |",
    ])
    for row in rows:
        lines.append(f"| {row['call_legs']:,} | {row['estimated_vcpu']:,} | {row['estimated_ram_gib']:,} | {row['estimated_servers']:,} | Same measured budget per leg, ideal scaling, 30% headroom; unvalidated |")
    lines.extend(["", "## Assumptions and practical limits", ""])
    lines.extend(f"- {assumption}" for assumption in report["scenario"]["assumptions"])
    lines.extend([
        "", "The large budgets reflect slow and variable short-run performance, especially the first ASR request. They are not efficient production sizing. More servers cannot by themselves solve poor single-call latency. Before committing infrastructure, measure long-lived warmed workers on the actual server CPU, monitor committed memory and paging as well as RSS, test multiple worker processes and language mixes, and define acceptable latency and queue-growth thresholds. Then re-estimate capacity from sustained throughput and repeatable latency under load.", "",
        "The prototype was not tested at 50–1,000 calls. No percentile latency, high-availability allowance, sustained-call capacity, or cloud CPU equivalence is claimed.", "",
        "## Reproduce", "", "```powershell", "python -m scripts.evaluation.estimate_capacity", "```", "",
        "Inputs:", "",
    ])
    lines.extend(f"- `{path.as_posix()}`" for path in INPUTS)
    lines.extend(["", "Current machine-readable scenario: `results/evaluation/capacity_estimates.json`. The initial two-run scenario remains unchanged under `results/baselines/capacity_estimates.json`. The 60 independent sequential clips provide accuracy and single-stream observations; they are not pooled as simultaneous-load measurements for this sizing formula."])
    destination = Path("docs/capacity_estimates.md")
    destination.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Selected provisional CPU budget per leg: {conservative_budget:.3f}")
    for row in rows:
        print(f"{row['call_legs']:4} legs: {row['estimated_vcpu']:5} estimated vCPU, {row['estimated_ram_gib']:5} GiB, {row['estimated_servers']:4} servers")
    print(f"Saved {output} and {destination}")


if __name__ == "__main__":
    main()
