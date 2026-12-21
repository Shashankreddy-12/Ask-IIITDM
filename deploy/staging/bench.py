"""Bounded synthetic benchmark for the deterministic staging entry point."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from math import ceil
from pathlib import Path
import statistics
import subprocess
from threading import Event, Thread
from time import perf_counter, sleep

import httpx

from .app import DeterministicGenerator

REQUEST = {"query": "Where does the academic calendar list course registration dates?",
           "filters": {"academic_term": "Jul-Nov 2025"}}
CONTAINERS = ("ask-iiitdm-staging-web-1", "ask-iiitdm-staging-api-1", "ask-iiitdm-staging-db-1")
BASES = {"staging": "http://127.0.0.1:8088/api", "native": "http://127.0.0.1:8089"}


def native_service():
    import os

    import psycopg
    from psycopg.conninfo import conninfo_to_dict
    from psycopg.rows import dict_row
    import uvicorn

    from apps.api.app.core.config import Settings
    from .app import create_app

    dsn = Settings().database_url.get_secret_value()
    address = conninfo_to_dict(dsn)
    if address.get("host") != "127.0.0.1" or address.get("port", "5432") != "5432":
        raise ValueError("Native comparison requires the verified original loopback database.")

    def read_only_connection():
        return psycopg.connect(dsn, connect_timeout=3, row_factory=dict_row, autocommit=True,
                               options="-c statement_timeout=5000 -c default_transaction_read_only=on")

    print(f"Native benchmark API PID: {os.getpid()}", flush=True)
    uvicorn.run(create_app(read_only_connection), host="127.0.0.1", port=8089,
                workers=1, access_log=False, log_level="warning")


def measure(client, base):
    start = perf_counter()
    try:
        response = client.post(f"{base}/answer", json=REQUEST)
    except httpx.HTTPError:
        return {"http": "transport_error", "ms": (perf_counter() - start) * 1000}
    row = {"http": response.status_code, "ms": (perf_counter() - start) * 1000}
    if response.is_success:
        payload = response.json()
        if payload["provider"] != DeterministicGenerator.provider or payload["usage"] is not None:
            raise RuntimeError("Unexpected generator or token usage.")
        row.update(semantic=payload["status"], retrieval_ms=payload["retrieval_ms"],
                   fixture_ms=payload["generation_ms"], admitted=payload["admitted_count"],
                   retrieved=payload["retrieved_count"], cited=len(payload["citations"]))
    return row


def percentile(values):
    values = sorted(values)
    if not values:
        return None
    return {"n": len(values), "p50": round(statistics.median(values), 3),
            "p95": round(values[ceil(len(values) * 0.95) - 1], 3)}


def summary(rows, elapsed):
    successes = [r for r in rows if r["http"] == 200]
    return {"requests": len(rows), "http": dict(Counter(str(r["http"]) for r in rows)),
            "semantic": dict(Counter(r["semantic"] for r in successes)),
            "wall_s": round(elapsed, 3), "success_rps": round(len(successes) / elapsed, 3),
            "end_to_end_ms": percentile(r["ms"] for r in successes),
            "retrieval_ms": percentile(r["retrieval_ms"] for r in successes),
            "fixture_ms": percentile(r["fixture_ms"] for r in successes if r["fixture_ms"] is not None)}


def batch(client, base, waves, width, spacing):
    rows = []
    start = perf_counter()
    with ThreadPoolExecutor(max_workers=width) as pool:
        for index in range(waves):
            began = perf_counter()
            futures = [pool.submit(measure, client, base) for _ in range(width)]
            rows.extend(future.result() for future in futures)
            if index + 1 < waves:
                sleep(max(0, spacing - (perf_counter() - began)))
    return summary(rows, perf_counter() - start)


def resource_samples(stop, results, mode, native_pid):
    previous = None
    commands = {
        "staging": ["docker", "stats", "--no-stream", "--format", "{{json .}}", *CONTAINERS],
        "native": ["pwsh", "-NoProfile", "-Command",
                   f"Get-Process -Id {native_pid} | Select-Object CPU,WorkingSet64 | ConvertTo-Json -Compress"],
    }
    while not stop.is_set():
        try:
            sample = subprocess.check_output(commands[mode], text=True, timeout=10)
            if mode == "staging":
                results.append([json.loads(line) for line in sample.splitlines()])
            else:
                process = json.loads(sample)
                now = perf_counter()
                cpu = 100 * (process["CPU"] - previous[1]) / (now - previous[0]) if previous else None
                previous = now, process["CPU"]
                results.append({"cpu_pct": cpu, "working_set_mib": process["WorkingSet64"] / 2**20})
        except (OSError, ValueError, subprocess.SubprocessError):
            results.append({"sample_error": True})
        stop.wait(0.5)


def run(mode, output, native_pid):
    base = BASES[mode]
    with httpx.Client(timeout=25, trust_env=False, limits=httpx.Limits(max_connections=18)) as client:
        ready = client.get(f"{base}/ready")
        if ready.status_code != 200 or ready.headers.get("x-ask-generation") != DeterministicGenerator.provider:
            raise RuntimeError("Expected the ready deterministic staging entry point.")
        results = {"mode": mode, "generator": DeterministicGenerator.provider, "resource_samples": []}
        stopped = Event()
        monitor = Thread(target=resource_samples, args=(stopped, results["resource_samples"], mode, native_pid), daemon=True)
        monitor.start()
        try:
            first = results["first_answer"] = measure(client, base)
            recovery = []
            if first["http"] != 200:
                # Let the first worker finish before testing the warm path. These are
                # paced diagnostic requests to an explicitly deterministic endpoint.
                for _ in range(3):
                    sleep(20)
                    recovery.append(measure(client, base))
                    if recovery[-1]["http"] == 200:
                        break
            if recovery:
                results["cold_recovery_probes"] = recovery
            results["warm_path_available"] = (recovery[-1] if recovery else first)["http"] == 200
            if results["warm_path_available"]:
                results["warmup"] = batch(client, base, 4, 1, 0.26)
                results["serial"] = batch(client, base, 30, 1, 0.24)
                results["three_concurrent"] = batch(client, base, 12, 3, 0.68)
                if mode == "staging":
                    sleep(2)
                    results["rate_burst"] = batch(client, base, 1, 16, 0)
        finally:
            stopped.set()
            monitor.join(timeout=11)
        with output.open("x", encoding="utf-8") as handle:
            json.dump(results, handle, indent=2)
        print(json.dumps({key: value for key, value in results.items() if key != "resource_samples"}, indent=2))
        print(f"Resource samples: {len(results['resource_samples'])}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("staging", "native", "serve-native"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--native-pid", type=int)
    args = parser.parse_args()
    if args.mode == "serve-native":
        native_service()
    elif args.output is None or args.output.parent.resolve() != Path("data/processed/phase9").resolve():
        parser.error("Use a fresh output under data/processed/phase9.")
    elif args.mode == "native" and not args.native_pid:
        parser.error("Pass the PID of the deterministic native server for resource measurement.")
    else:
        run(args.mode, args.output, args.native_pid)


if __name__ == "__main__":
    main()
