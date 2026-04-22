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


def _results_heading(medians_df: pd.DataFrame) -> str:
    if medians_df.empty or "run_count" not in medians_df.columns:
        return "Median Results"
    run_count = pd.to_numeric(medians_df["run_count"], errors="coerce").dropna()
    if not run_count.empty and (run_count <= 1).all():
        return "Current Run Results"
    return "Median Results"


def _scenario_takeaways(medians_df: pd.DataFrame) -> list[str]:
    if medians_df.empty:
        return []

    data = medians_df.copy()
    for column in (
        "throughput_mbps",
        "loaded_rtt_ms_p95",
        "retransmission_ratio",
        "cwnd_max",
    ):
        if column in data.columns:
            data[column] = pd.to_numeric(data[column], errors="coerce")

    bullets: list[str] = []
    wifi = data[data["scenario"] == "wifi"].set_index("algorithm")
    if {"bbr", "reno", "cubic"}.issubset(wifi.index):
        bullets.append(
            "- Wi-Fi: BBR reaches "
            f"{_format(wifi.at['bbr', 'throughput_mbps'])} Mbps, while Reno and "
            f"CUBIC stay near {_format(wifi.at['reno', 'throughput_mbps'])} and "
            f"{_format(wifi.at['cubic', 'throughput_mbps'])} Mbps. This is mainly "
            "a path-utilization difference under random loss, not a latency one."
        )

    starlink = data[data["scenario"] == "starlink"].set_index("algorithm")
    if {"bbr", "reno", "cubic"}.issubset(starlink.index):
        bullets.append(
            "- Starlink-like: BBR is the only TCP algorithm that meaningfully fills "
            "the long path in the current run, at "
            f"{_format(starlink.at['bbr', 'throughput_mbps'])} Mbps versus "
            f"{_format(starlink.at['cubic', 'throughput_mbps'])} Mbps for CUBIC and "
            f"{_format(starlink.at['reno', 'throughput_mbps'])} Mbps for Reno."
        )

    bufferbloat = data[data["scenario"] == "bufferbloat"].set_index("algorithm")
    if {"bbr", "reno", "cubic"}.issubset(bufferbloat.index):
        bullets.append(
            "- Bufferbloat: throughput stays close to line rate for all algorithms, "
            "but loaded RTT p95 is "
            f"{_format(bufferbloat.at['bbr', 'loaded_rtt_ms_p95'])} ms for BBR "
            f"versus {_format(bufferbloat.at['cubic', 'loaded_rtt_ms_p95'])} ms for "
            f"CUBIC and {_format(bufferbloat.at['reno', 'loaded_rtt_ms_p95'])} ms "
            "for Reno. This is the clearest latency-under-load result."
        )

    if {"scenario", "algorithm", "cwnd_max"}.issubset(data.columns):
        tcp_rows = data[data["algorithm"].isin(("reno", "cubic", "bbr"))]
        if not tcp_rows.empty and tcp_rows["cwnd_max"].dropna().any():
            peak = tcp_rows.sort_values("cwnd_max", ascending=False).iloc[0]
            bullets.append(
                "- TCP CWND values are reported in segments. The largest observed "
                "TCP window in the current dataset is "
                f"{_format(peak.get('cwnd_max'))} segments "
                f"({peak.get('scenario')} / {str(peak.get('algorithm')).upper()})."
            )

    bullets.append(
        "- QUIC sender state, where available, should be read from the separate "
        "aioquic sender-state plots rather than from the TCP CWND figures."
    )
    return bullets


def build_markdown(raw_root: Path, results_dir: Path) -> str:
    runs_path, medians_path = aggregate(raw_root, results_dir)
    runs_df = pd.read_csv(runs_path) if runs_path.exists() else pd.DataFrame()
    medians_df = pd.read_csv(medians_path) if medians_path.exists() else pd.DataFrame()
    results_heading = _results_heading(medians_df)
    summary_label = "current-run" if results_heading == "Current Run Results" else "median"

    lines = [
        "# Experiment Summary",
        "",
        "This file is generated from raw experiment artifacts. Use the notebooks for",
        "interactive inspection and the PNG files in `results/plots` for report-ready",
        "figures.",
        "",
        f"The {summary_label} table uses completed run artifacts only and excludes skipped or",
        "failed runs. QUIC rows marked `partial_ok` mean the client did not emit a",
        "complete JSON result, but the server-side QUIC receiver recorded bytes and",
        "throughput.",
        "",
        f"## {results_heading}",
        "",
        "| Scenario | Algorithm | Runs | Throughput (Mbps) | Goodput (Mbps) | Goodput Ratio | Recovery (s) | Retrans Ratio | TCP RTT p95 (ms) | Loaded RTT p95 (ms) | Loaded RTT max (ms) | Loaded Jitter (ms) | Ping Loss | CWND max (segments) |",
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

    takeaways = _scenario_takeaways(medians_df)
    if takeaways:
        lines.extend(["", "## Key Takeaways", ""])
        lines.extend(takeaways)

    lines.extend(
        [
            "",
            "## Notes For The Written Report",
            "",
            "- TCP CWND plots use segments, derived from Linux `ss` output.",
            "- QUIC sender-state plots use aioquic internal congestion window and",
            "  bytes-in-flight metrics and are not directly interchangeable with TCP",
            "  CWND figures.",
            "- Explain QUIC congestion-control mode explicitly; aioquic fallback is",
            "  not a like-for-like CUBIC/BBR comparison.",
            "- If BBR is missing from the results table, it was unavailable in the",
            "  current kernel and must not be claimed as a current-run result.",
            "- For bufferbloat, prefer end-to-end RTT under load and the time-series",
            "  scenario timeline over throughput alone.",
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
