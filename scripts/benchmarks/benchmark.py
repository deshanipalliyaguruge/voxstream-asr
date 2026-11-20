"""Paced WebSocket load with client latency and local process measurements."""

import argparse
import asyncio
import json
import platform
import time
import wave
from datetime import datetime, timezone
from pathlib import Path

import psutil
from websockets.asyncio.client import connect


def find_services():
    services = []
    for process in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            name = (process.info["name"] or "").lower()
            command = " ".join(process.info["cmdline"] or [])
            if name in ("qwen3-asr-server.exe", "qwen3-asr-server"):
                role = "asr"
            elif "python" in name and "uvicorn" in command and "backend.main:app" in command:
                role = "backend"
            else:
                continue
            process.cpu_percent()
            services.append((process, role))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    if not any(role == "asr" for _, role in services):
        raise RuntimeError("No readable qwen3-asr-server process found. Start the C++ server first.")
    if not any(role == "backend" for _, role in services):
        raise RuntimeError("No readable Uvicorn backend process found. Start the Python backend first.")
    return services


def cpu_name():
    if platform.system() == "Windows":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                return winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
        except OSError:
            pass
    return platform.processor()


async def sample_resources(services, samples, stopped):
    psutil.cpu_percent()
    logical_cpus = psutil.cpu_count() or 1
    started = time.perf_counter()
    while not stopped.is_set():
        try:
            await asyncio.wait_for(stopped.wait(), timeout=0.5)
        except asyncio.TimeoutError:
            pass
        roles = {role: {"rss_mib": 0.0, "cpu_machine_percent": 0.0} for role in ("asr", "backend")}
        missing = []
        for process, role in services:
            try:
                roles[role]["rss_mib"] += process.memory_info().rss / 2**20
                roles[role]["cpu_machine_percent"] += process.cpu_percent() / logical_cpus
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                missing.append(process.pid)
        samples.append({
            "elapsed_seconds": round(time.perf_counter() - started, 3),
            "system_cpu_percent": psutil.cpu_percent(),
            "available_ram_mib": round(psutil.virtual_memory().available / 2**20, 1),
            "roles": roles,
            "unreadable_pids": missing,
        })


async def run_stream(index, pcm, url, timeout):
    result = {"stream": index, "success": False, "events": []}
    first_sent_at = None
    end_sent_at = None
    first_text_ms = None
    tasks = []

    async def send_audio(socket):
        nonlocal first_sent_at, end_sent_at
        first_sent_at = time.perf_counter()
        for offset in range(0, len(pcm), 3200):
            chunk = pcm[offset:offset + 3200]
            await socket.send(chunk)
            target = first_sent_at + (offset + len(chunk)) / 32000
            await asyncio.sleep(max(0, target - time.perf_counter()))
        end_sent_at = time.perf_counter()
        await socket.send("end")
        result["sending_seconds"] = round(end_sent_at - first_sent_at, 3)

    async def receive(socket):
        nonlocal first_text_ms
        async for raw in socket:
            event = json.loads(raw)
            now = time.perf_counter()
            if event["type"] == "audio_received":
                continue
            if first_sent_at is not None:
                event["client_elapsed_seconds"] = round(now - first_sent_at, 3)
            result["events"].append(event)
            if event["type"] == "error":
                raise RuntimeError(event.get("message", "Backend error"))
            if event["type"] == "transcript" and event.get("text", "").strip() and first_text_ms is None:
                first_text_ms = (now - first_sent_at) * 1000
            if event["type"] == "complete":
                if end_sent_at is None:
                    raise RuntimeError("Completion received before sending ended")
                result.update({
                    "success": True,
                    "client_first_text_ms": round(first_text_ms, 1) if first_text_ms is not None else None,
                    "client_finalization_ms": round((now - end_sent_at) * 1000, 1),
                    "client_total_seconds": round(now - first_sent_at, 3),
                    "text": event.get("text", ""),
                })
                return
        raise RuntimeError("Connection closed before completion")

    try:
        async with asyncio.timeout(timeout):
            async with connect(url, open_timeout=10) as socket:
                ready = json.loads(await asyncio.wait_for(socket.recv(), timeout=10))
                if ready.get("type") != "ready":
                    raise RuntimeError(f"Backend not ready: {ready}")
                result["configuration"] = ready
                tasks = [asyncio.create_task(send_audio(socket)), asyncio.create_task(receive(socket))]
                await asyncio.gather(*tasks)
    except Exception as exc:
        result["success"] = False
        result["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
    return result


async def benchmark(args, pcm, services):
    samples = []
    stopped = asyncio.Event()
    monitor = asyncio.create_task(sample_resources(services, samples, stopped))
    try:
        streams = await asyncio.gather(*[
            run_stream(index + 1, pcm, args.url, args.timeout)
            for index in range(args.streams)
        ])
    finally:
        stopped.set()
        await monitor
    return streams, samples


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio", type=Path, default=Path("samples/demo/english_16k.wav"))
    parser.add_argument("--streams", type=int, choices=range(1, 9), default=1)
    parser.add_argument("--timeout", type=float, default=180)
    parser.add_argument("--url", default="ws://127.0.0.1:8000/ws/transcribe")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    with wave.open(str(args.audio), "rb") as audio:
        if (audio.getframerate(), audio.getnchannels(), audio.getsampwidth(), audio.getcomptype()) != (16000, 1, 2, "NONE"):
            parser.error("Audio must be 16 kHz mono PCM16 WAV")
        pcm = audio.readframes(audio.getnframes())
    if not pcm or len(pcm) > 600 * 32000:
        parser.error("Audio must be nonempty and no longer than 600 seconds")
    services = find_services()
    print(f"Testing {args.streams} paced stream(s), {len(pcm) / 32000:.2f} seconds each.", flush=True)
    print("Do not run another transcription during this measurement.", flush=True)
    streams, samples = asyncio.run(benchmark(args, pcm, services))
    summary = {
        "successful_streams": sum(stream["success"] for stream in streams),
        "failed_streams": sum(not stream["success"] for stream in streams),
        "system_cpu_sample_mean_percent": round(sum(s["system_cpu_percent"] for s in samples) / len(samples), 1),
        "system_cpu_sample_peak_percent": max(s["system_cpu_percent"] for s in samples),
        "application_cpu_sample_peak_machine_percent": round(max(sum(r["cpu_machine_percent"] for r in s["roles"].values()) for s in samples), 1),
        "application_rss_sample_peak_mib": round(max(sum(r["rss_mib"] for r in s["roles"].values()) for s in samples), 1),
        "asr_rss_sample_peak_mib": round(max(s["roles"]["asr"]["rss_mib"] for s in samples), 1),
        "resource_sampling_incomplete": any(s["unreadable_pids"] for s in samples),
    }
    report = {
        "measurement_type": "actual local measurement",
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
        "hardware": {"cpu": cpu_name(), "physical_cores": psutil.cpu_count(logical=False), "logical_cpus": psutil.cpu_count(), "ram_gib": round(psutil.virtual_memory().total / 2**30, 2), "os": platform.platform()},
        "configuration": {"audio": args.audio.as_posix(), "audio_seconds": len(pcm) / 32000, "streams": args.streams, "delivery_chunk_ms": 100, "timeout_seconds": args.timeout, "runtime": "qwen3-asr.cpp CPU server", "model": "Qwen3-ASR-0.6B Q8 GGUF", "server_threads": "Configured externally; record the actual server launch command.", "warmup": "No automatic warm-up; existing server state is preserved."},
        "monitored_processes": [{"pid": p.pid, "role": role} for p, role in services],
        "measurement_notes": "Approximate 0.5-second samples across the entire run including finalization. System CPU includes other applications. Application CPU is normalized to all logical CPUs (100% = entire machine). Application memory sums process RSS and may double-count shared pages; this is not unique physical memory or committed memory. Process selection is captured at startup. Sampling peaks may miss shorter spikes. The load generator is excluded from application RSS but contributes to system CPU.",
        "summary": summary, "streams": streams, "resource_samples": samples,
    }
    output = args.output or Path("results/benchmarks") / f"benchmark_{args.streams}streams_{datetime.now(timezone.utc):%Y%m%dT%H%M%S%fZ}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    for stream in streams:
        print(f"Stream {stream['stream']}: " + (
            f"first text {stream['client_first_text_ms']} ms; finalization {stream['client_finalization_ms']} ms"
            if stream["success"] else stream["error"]
        ))
    print(f"Saved: {output}")


if __name__ == "__main__":
    main()
