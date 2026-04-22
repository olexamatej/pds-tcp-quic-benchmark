#!/usr/bin/env python3
"""Load PDS experiment artifacts from flat or run-id result layouts."""

from __future__ import annotations

import csv
import json
import statistics
from dataclasses import dataclass
from pathlib import Path


ALGORITHMS = ("reno", "cubic", "bbr", "quic")


@dataclass(frozen=True)
class RunArtifacts:
    scenario: str
    algorithm: str
    run_id: str
    run_index: int
    result_json: Path
    pcap: Path | None
    cwnd_csv: Path | None
    quic_sender_state_csv: Path | None
    ping_csv: Path | None
    metadata_json: Path | None


def load_json(path: Path | None) -> dict | None:
    if not path or not path.exists():
        return None
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (json.JSONDecodeError, OSError):
        return None


def iter_runs(raw_root: Path, include_legacy: bool = False) -> list[RunArtifacts]:
    """Return runs from the run-id layout, optionally including legacy flat files."""
    runs: list[RunArtifacts] = []
    if not raw_root.exists():
        return runs

    for scenario_dir in sorted(path for path in raw_root.iterdir() if path.is_dir()):
        scenario = scenario_dir.name

        for algorithm_dir in sorted(path for path in scenario_dir.iterdir() if path.is_dir()):
            algorithm = algorithm_dir.name
            for run_dir in sorted(path for path in algorithm_dir.iterdir() if path.is_dir()):
                result_json = run_dir / "result.json"
                if not result_json.exists():
                    continue
                run_index = _parse_run_index(run_dir.name)
                runs.append(
                    RunArtifacts(
                        scenario=scenario,
                        algorithm=algorithm,
                        run_id=run_dir.name,
                        run_index=run_index,
                        result_json=result_json,
                        pcap=_optional(run_dir / "capture.pcap"),
                        cwnd_csv=_optional(run_dir / "cwnd.csv"),
                        quic_sender_state_csv=_optional(
                            run_dir / "quic_sender_state.csv"
                        ),
                        ping_csv=_optional(run_dir / "ping.csv"),
                        metadata_json=_optional(run_dir / "metadata.json"),
                    )
                )

        if include_legacy:
            for algorithm in ALGORITHMS:
                result_json = scenario_dir / f"{algorithm}.json"
                if not result_json.exists():
                    continue
                runs.append(
                    RunArtifacts(
                        scenario=scenario,
                        algorithm=algorithm,
                        run_id="legacy",
                        run_index=1,
                        result_json=result_json,
                        pcap=_optional(scenario_dir / f"{algorithm}.pcap"),
                        cwnd_csv=_optional(scenario_dir / f"{algorithm}_cwnd.csv"),
                        quic_sender_state_csv=None,
                        ping_csv=_optional(scenario_dir / f"{algorithm}_ping.csv"),
                        metadata_json=None,
                    )
                )

    return runs


def _optional(path: Path) -> Path | None:
    return path if path.exists() else None


def _parse_run_index(name: str) -> int:
    try:
        return int(name.rsplit("_", 1)[-1])
    except ValueError:
        return 1


def extract_status(payload: dict | None) -> str:
    if not payload:
        return "missing"
    status = payload.get("status")
    if isinstance(status, str):
        return status
    metrics = payload.get("pds_metrics", {})
    status = metrics.get("status")
    if isinstance(status, str):
        return status
    return "ok"


def extract_throughput_mbps(payload: dict | None, algorithm: str) -> float | None:
    if not payload:
        return None

    if algorithm == "quic":
        server_metrics = payload.get("server_metrics")
        if isinstance(server_metrics, dict) and "throughput_mbps" in server_metrics:
            return _as_float(server_metrics.get("throughput_mbps"))

    if "throughput_mbps" in payload:
        return _as_float(payload.get("throughput_mbps"))

    if "end" in payload:
        end = payload.get("end", {})
        summary = end.get("sum_received") or end.get("sum_sent")
        if isinstance(summary, dict):
            bps = _as_float(summary.get("bits_per_second"))
            return bps / 1_000_000.0 if bps is not None else None

    return None


def extract_recovery_time(payload: dict | None) -> float | None:
    if not payload:
        return None
    metrics = payload.get("pds_metrics", {})
    return _as_float(metrics.get("recovery_time_s"))


def ping_stats(path: Path | None) -> dict[str, float | int | None]:
    values = []
    sequences = []
    if path and path.exists():
        with open(path, newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                value = _as_float(row.get("rtt_ms"))
                if value is not None:
                    values.append(value)
                sequence = _as_float(row.get("seq"))
                if sequence is not None:
                    sequences.append(int(sequence))

    ping_loss_ratio = None
    if sequences:
        unique_sequences = sorted(set(sequences))
        expected = unique_sequences[-1] - unique_sequences[0] + 1
        if expected > 0:
            missing = max(expected - len(unique_sequences), 0)
            ping_loss_ratio = missing / expected

    return {
        "ping_samples": len(values),
        "loaded_rtt_ms_avg": statistics.mean(values) if values else None,
        "loaded_rtt_ms_p95": percentile(values, 95),
        "loaded_rtt_ms_max": max(values) if values else None,
        "loaded_rtt_ms_std": statistics.pstdev(values) if len(values) > 1 else None,
        "ping_loss_ratio": ping_loss_ratio,
    }


def cwnd_stats(path: Path | None) -> dict[str, float | int | None]:
    values = []
    if path and path.exists():
        with open(path, newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                value = _as_float(row.get("cwnd"))
                if value is not None:
                    values.append(value)

    return {
        "cwnd_samples": len(values),
        "cwnd_avg": statistics.mean(values) if values else None,
        "cwnd_max": max(values) if values else None,
    }


def _effective_status(payload: dict | None, algorithm: str) -> str:
    status = extract_status(payload)
    if (
        algorithm == "quic"
        and status == "error"
        and isinstance(payload, dict)
        and isinstance(payload.get("server_metrics"), dict)
    ):
        server_metrics = payload["server_metrics"]
        bytes_received = _as_float(server_metrics.get("bytes_received")) or 0.0
        if server_metrics.get("status") == "ok" and bytes_received > 0:
            return "partial_ok"
    return status


def extract_sender_throughput_mbps(payload: dict | None, algorithm: str) -> float | None:
    if not payload:
        return None

    if algorithm == "quic":
        if _as_float(payload.get("bytes_sent")) is None:
            return None
        return _as_float(payload.get("throughput_mbps"))

    sum_sent = payload.get("end", {}).get("sum_sent")
    if isinstance(sum_sent, dict):
        bps = _as_float(sum_sent.get("bits_per_second"))
        return bps / 1_000_000.0 if bps is not None else None
    return None


def extract_goodput_mbps(payload: dict | None, algorithm: str) -> float | None:
    if not payload:
        return None

    if algorithm == "quic":
        server_metrics = payload.get("server_metrics")
        if isinstance(server_metrics, dict):
            return _as_float(server_metrics.get("throughput_mbps"))
        return _as_float(payload.get("throughput_mbps"))

    sum_received = payload.get("end", {}).get("sum_received")
    if isinstance(sum_received, dict):
        bps = _as_float(sum_received.get("bits_per_second"))
        return bps / 1_000_000.0 if bps is not None else None
    return None


def extract_goodput_ratio(payload: dict | None, algorithm: str) -> float | None:
    if not payload:
        return None

    if algorithm == "quic":
        server_metrics = payload.get("server_metrics")
        if not isinstance(server_metrics, dict):
            return None
        received = _as_float(server_metrics.get("bytes_received"))
        sent = _as_float(payload.get("bytes_sent"))
    else:
        end = payload.get("end", {})
        sum_sent = end.get("sum_sent")
        sum_received = end.get("sum_received")
        if not isinstance(sum_sent, dict) or not isinstance(sum_received, dict):
            return None
        sent = _as_float(sum_sent.get("bytes"))
        received = _as_float(sum_received.get("bytes"))

    if sent is None or sent <= 0 or received is None:
        return None
    return received / sent


def build_rows(raw_root: Path, include_legacy: bool = False) -> list[dict]:
    rows = []
    for run in iter_runs(raw_root, include_legacy=include_legacy):
        payload = load_json(run.result_json)
        metadata = load_json(run.metadata_json)
        row = {
            "scenario": run.scenario,
            "algorithm": run.algorithm,
            "run_id": run.run_id,
            "run_index": run.run_index,
            "status": _effective_status(payload, run.algorithm),
            "is_legacy": run.run_id == "legacy",
            "throughput_mbps": extract_throughput_mbps(payload, run.algorithm),
            "sender_throughput_mbps": extract_sender_throughput_mbps(
                payload, run.algorithm
            ),
            "goodput_mbps": extract_goodput_mbps(payload, run.algorithm),
            "goodput_ratio": extract_goodput_ratio(payload, run.algorithm),
            "recovery_time_s": extract_recovery_time(payload),
            "implementation": payload.get("implementation") if payload else None,
            "result_json": str(run.result_json),
            "pcap": str(run.pcap) if run.pcap else None,
            "cwnd_csv": str(run.cwnd_csv) if run.cwnd_csv else None,
            "quic_sender_state_csv": (
                str(run.quic_sender_state_csv) if run.quic_sender_state_csv else None
            ),
            "ping_csv": str(run.ping_csv) if run.ping_csv else None,
        }
        if metadata:
            row["qdisc_profile"] = metadata.get("qdisc_profile")
            row["active_cc"] = metadata.get("active_cc")
            row["quic_cc_mode"] = metadata.get("quic_cc_mode")
        row.update(ping_stats(run.ping_csv))
        row.update(cwnd_stats(run.cwnd_csv))
        rows.append(row)
    return rows


def percentile(values: list[float], percentile_value: int) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = round((len(ordered) - 1) * percentile_value / 100)
    return ordered[int(index)]


def _as_float(value) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
