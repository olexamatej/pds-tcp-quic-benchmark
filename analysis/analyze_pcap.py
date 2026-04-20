#!/usr/bin/env python3
"""Analyze packet captures with tshark and export key metrics."""

from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

try:
    from analysis.results_loader import iter_runs
except ImportError:
    from results_loader import iter_runs  # type: ignore[no-redef]


def _scan_pcap(pcap_file: Path, timeout: int) -> tuple[dict[str, int], list[float], str | None]:
    counts = {
        "tcp_packets": 0,
        "udp_packets": 0,
        "quic_packets": 0,
        "retransmissions": 0,
    }
    rtt_values = []
    try:
        result = subprocess.run(
            [
                "tshark",
                "-r",
                str(pcap_file),
                "-T",
                "fields",
                "-e",
                "frame.protocols",
                "-e",
                "tcp.analysis.retransmission",
                "-e",
                "tcp.analysis.ack_rtt",
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout,
        )
    except FileNotFoundError:
        return counts, rtt_values, "tshark not found"
    except subprocess.TimeoutExpired:
        return counts, rtt_values, f"tshark timed out after {timeout}s"

    if result.returncode != 0:
        return counts, rtt_values, result.stderr.strip() or "tshark failed"

    for line in result.stdout.splitlines():
        protocols, retransmission, rtt = (line.split("\t") + ["", "", ""])[:3]
        protocol_tokens = set(protocols.split(":"))
        if "tcp" in protocol_tokens:
            counts["tcp_packets"] += 1
        if "udp" in protocol_tokens:
            counts["udp_packets"] += 1
        if "quic" in protocol_tokens:
            counts["quic_packets"] += 1
        if retransmission:
            counts["retransmissions"] += 1
        if rtt:
            try:
                rtt_values.append(float(rtt) * 1000.0)
            except ValueError:
                continue

    return counts, rtt_values, None


def analyze_pcap(pcap_file: Path, timeout: int = 120) -> dict:
    """Extract packet count, retransmissions, and RTT statistics."""
    counts, rtt_values, error = _scan_pcap(pcap_file, timeout=timeout)
    total_tcp = counts["tcp_packets"]
    retransmissions = counts["retransmissions"]

    metrics = {
        "pcap_file": str(pcap_file),
        "analysis_error": error,
        "tcp_packets": total_tcp,
        "udp_packets": counts["udp_packets"],
        "quic_packets": counts["quic_packets"],
        "retransmissions": retransmissions,
        "retransmission_ratio": (retransmissions / total_tcp) if total_tcp else None,
        "rtt_ms_avg": statistics.mean(rtt_values) if rtt_values else None,
        "rtt_ms_p95": None,
        "rtt_ms_std": statistics.pstdev(rtt_values) if len(rtt_values) > 1 else None,
        "rtt_sample_count": len(rtt_values),
    }

    if rtt_values:
        ordered = sorted(rtt_values)
        index = int(round((len(ordered) - 1) * 0.95))
        metrics["rtt_ms_p95"] = ordered[index]

    return metrics


def _analyze_run(args: tuple[str, str, str, str, int]) -> tuple[str, str, str, dict]:
    scenario, algorithm, run_id, pcap_file, timeout = args
    return scenario, algorithm, run_id, analyze_pcap(Path(pcap_file), timeout=timeout)


def analyze_all(
    raw_root: Path,
    timeout: int = 120,
    jobs: int = 1,
    include_legacy: bool = False,
) -> dict:
    """Analyze all pcap files under flat or run-id results layouts."""
    summary: dict[str, dict[str, dict]] = {}
    if not raw_root.exists():
        return summary

    tasks = [
        (run.scenario, run.algorithm, run.run_id, str(run.pcap), timeout)
        for run in iter_runs(raw_root, include_legacy=include_legacy)
        if run.pcap
    ]

    if jobs <= 1 or len(tasks) <= 1:
        for task in tasks:
            scenario, algorithm, run_id, metrics = _analyze_run(task)
            scenario_summary = summary.setdefault(scenario, {})
            algorithm_summary = scenario_summary.setdefault(algorithm, {})
            algorithm_summary[run_id] = metrics
        return summary

    worker_count = min(jobs, len(tasks))
    with ProcessPoolExecutor(max_workers=worker_count) as executor:
        futures = [executor.submit(_analyze_run, task) for task in tasks]
        for future in as_completed(futures):
            scenario, algorithm, run_id, metrics = future.result()
            scenario_summary = summary.setdefault(scenario, {})
            algorithm_summary = scenario_summary.setdefault(algorithm, {})
            algorithm_summary[run_id] = metrics

    return {
        scenario: {
            algorithm: dict(sorted(runs.items()))
            for algorithm, runs in sorted(algorithms.items())
        }
        for scenario, algorithms in sorted(summary.items())
    }


def default_jobs() -> int:
    """Use a conservative default so tshark jobs do not swamp small machines."""
    cpu_count = os.cpu_count() or 1
    return max(1, min(cpu_count, 4))


def parse_jobs(value: str) -> int:
    if value.lower() == "auto":
        return default_jobs()
    jobs = int(value)
    if jobs < 1:
        raise argparse.ArgumentTypeError("--jobs must be >= 1 or 'auto'")
    return jobs


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Analyze pcap files using tshark")
    parser.add_argument("--pcap", help="Single pcap file path")
    parser.add_argument("--raw-root", default="results/raw", help="Raw results root")
    parser.add_argument(
        "--out", default="results/pcap_summary.json", help="Output JSON path"
    )
    parser.add_argument("--timeout", type=int, default=120, help="Seconds per pcap")
    parser.add_argument(
        "--jobs",
        type=parse_jobs,
        default=1,
        help="Parallel pcap analysis jobs, or 'auto' for up to 4 jobs",
    )
    parser.add_argument(
        "--include-legacy",
        action="store_true",
        help="Include old flat pcap artifacts in the pcap summary",
    )
    return parser.parse_args()


if __name__ == "__main__":
    arguments = parse_args()

    if arguments.pcap:
        result = analyze_pcap(Path(arguments.pcap), timeout=arguments.timeout)
    else:
        result = analyze_all(
            Path(arguments.raw_root),
            timeout=arguments.timeout,
            jobs=arguments.jobs,
            include_legacy=arguments.include_legacy,
        )

    output_path = Path(arguments.out)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2)

    print(f"Saved: {output_path}")
