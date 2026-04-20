#!/usr/bin/env python3
"""Generate a compact markdown report from experiment outputs."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

try:
    from analysis.aggregate_results import aggregate
except ImportError:
    from aggregate_results import aggregate  # type: ignore[no-redef]


def _format(value) -> str:
    if pd.isna(value):
        return "-"
    if isinstance(value, float):
        return f"{value:.3f}"
    return str(value)


def build_markdown(raw_root: Path, results_dir: Path) -> str:
    runs_path, medians_path = aggregate(raw_root, results_dir)
    runs_df = pd.read_csv(runs_path) if runs_path.exists() else pd.DataFrame()
    medians_df = pd.read_csv(medians_path) if medians_path.exists() else pd.DataFrame()

    lines = [
        "# Experiment Summary",
        "",
        "This file is generated from raw experiment artifacts. Use the notebooks for",
        "interactive inspection and the PNG files in `results/plots` for report-ready",
        "figures.",
        "",
        "The median table uses current run-id artifacts only and excludes skipped or",
        "failed runs. QUIC rows marked `partial_ok` mean the client did not emit a",
        "complete JSON result, but the server-side QUIC receiver recorded bytes and",
        "throughput.",
        "",
        "## Median Results",
        "",
        "| Scenario | Algorithm | Runs | Throughput (Mbps) | Goodput (Mbps) | Goodput Ratio | Recovery (s) | Retrans Ratio | TCP RTT p95 (ms) | Loaded RTT p95 (ms) | Loaded RTT max (ms) | Loaded Jitter (ms) | Ping Loss | CWND max |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]

    if medians_df.empty:
        lines.append("| - | - | 0 | - | - | - | - | - | - | - | - | - | - | - |")
    else:
        for _, row in medians_df.sort_values(["scenario", "algorithm"]).iterrows():
            lines.append(
                "| "
                + " | ".join(
                    [
                        _format(row.get("scenario")),
                        _format(row.get("algorithm")),
                        _format(row.get("run_count")),
                        _format(row.get("throughput_mbps")),
                        _format(row.get("goodput_mbps")),
                        _format(row.get("goodput_ratio")),
                        _format(row.get("recovery_time_s")),
                        _format(row.get("retransmission_ratio")),
                        _format(row.get("rtt_ms_p95")),
                        _format(row.get("loaded_rtt_ms_p95")),
                        _format(row.get("loaded_rtt_ms_max")),
                        _format(row.get("loaded_rtt_ms_std")),
                        _format(row.get("ping_loss_ratio")),
                        _format(row.get("cwnd_max")),
                    ]
                )
                + " |"
            )

    lines.extend(
        [
            "",
            "## Run Status",
            "",
            "| Scenario | Algorithm | Run | Status | Implementation | Result JSON |",
            "|---|---|---:|---|---|---|",
        ]
    )

    if runs_df.empty:
        lines.append("| - | - | - | missing | - | - |")
    else:
        for _, row in runs_df.sort_values(
            ["scenario", "algorithm", "run_index"]
        ).iterrows():
            lines.append(
                "| "
                + " | ".join(
                    [
                        _format(row.get("scenario")),
                        _format(row.get("algorithm")),
                        _format(row.get("run_index")),
                        _format(row.get("status")),
                        _format(row.get("implementation")),
                        _format(row.get("result_json")),
                    ]
                )
                + " |"
            )

    lines.extend(
        [
            "",
            "## Notes For The Written Report",
            "",
            "- Use TCP CWND plots only for Reno, CUBIC, and BBR where available.",
            "- Use QUIC throughput, handshake, RTT/loss/qlog data if available.",
            "- Explain QUIC congestion-control mode explicitly; aioquic fallback is",
            "  not a like-for-like CUBIC/BBR comparison.",
            "- If BBR is missing from the median table, it was unavailable in the",
            "  current kernel and must not be claimed as a current-run result.",
            "- For bufferbloat, prefer loaded RTT p95/max over throughput as the main",
            "  evidence.",
        ]
    )

    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build markdown report summary")
    parser.add_argument("--raw-root", default="results/raw")
    parser.add_argument("--results-dir", default="results")
    parser.add_argument("--out", default="results/report_summary.md")
    return parser.parse_args()


if __name__ == "__main__":
    arguments = parse_args()
    markdown = build_markdown(Path(arguments.raw_root), Path(arguments.results_dir))

    output_path = Path(arguments.out)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as handle:
        handle.write(markdown)

    print(f"Saved: {output_path}")
