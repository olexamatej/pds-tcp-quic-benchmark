#!/usr/bin/env python3
"""Aggregate experiment runs into CSV summary tables."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

try:
    from analysis.results_loader import build_rows
except ImportError:
    from results_loader import build_rows  # type: ignore[no-redef]


NUMERIC_COLUMNS = (
    "throughput_mbps",
    "sender_throughput_mbps",
    "goodput_mbps",
    "goodput_ratio",
    "recovery_time_s",
    "loaded_rtt_ms_avg",
    "loaded_rtt_ms_p95",
    "loaded_rtt_ms_max",
    "loaded_rtt_ms_std",
    "ping_loss_ratio",
    "retransmission_ratio",
    "rtt_ms_avg",
    "rtt_ms_p95",
    "rtt_ms_std",
    "cwnd_avg",
    "cwnd_max",
)


def _load_pcap_summary(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (json.JSONDecodeError, OSError):
        return {}


def _merge_pcap_metrics(runs_df: pd.DataFrame, pcap_summary: dict) -> pd.DataFrame:
    if runs_df.empty or not pcap_summary:
        return runs_df

    rows = []
    for _, row in runs_df.iterrows():
        merged = row.to_dict()
        scenario = merged.get("scenario")
        algorithm = merged.get("algorithm")
        run_id = merged.get("run_id")
        metrics = (
            pcap_summary.get(str(scenario), {})
            .get(str(algorithm), {})
            .get(str(run_id), {})
        )
        if metrics:
            for key in (
                "tcp_packets",
                "udp_packets",
                "quic_packets",
                "retransmissions",
                "retransmission_ratio",
                "rtt_ms_avg",
                "rtt_ms_p95",
                "rtt_ms_std",
            ):
                merged[key] = metrics.get(key)
        rows.append(merged)
    return pd.DataFrame(rows)


def aggregate(
    raw_root: Path,
    out_dir: Path,
    pcap_summary_path: Path | None = None,
    include_legacy: bool = False,
    median_statuses: tuple[str, ...] = ("ok", "partial_ok"),
) -> tuple[Path, Path]:
    rows = build_rows(raw_root, include_legacy=include_legacy)
    out_dir.mkdir(parents=True, exist_ok=True)

    runs_df = pd.DataFrame(rows)
    if runs_df.empty:
        runs_df = pd.DataFrame(
            columns=[
                "scenario",
                "algorithm",
                "run_id",
                "run_index",
                "status",
                "throughput_mbps",
                "recovery_time_s",
                "loaded_rtt_ms_p95",
            ]
        )
    if pcap_summary_path is None:
        pcap_summary_path = out_dir / "pcap_summary.json"
    runs_df = _merge_pcap_metrics(runs_df, _load_pcap_summary(pcap_summary_path))
    runs_path = out_dir / "summary_runs.csv"
    runs_df.to_csv(runs_path, index=False)

    median_source = runs_df.copy()
    if "status" in median_source.columns:
        median_source = median_source[median_source["status"].isin(median_statuses)]
    if "is_legacy" in median_source.columns and not include_legacy:
        median_source = median_source[~median_source["is_legacy"].fillna(False)]

    if median_source.empty:
        median_df = pd.DataFrame(
            columns=[
                "scenario",
                "algorithm",
                "throughput_mbps",
                "recovery_time_s",
                "loaded_rtt_ms_p95",
                "run_count",
            ]
        )
    else:
        for column in NUMERIC_COLUMNS:
            if column in median_source.columns:
                median_source[column] = pd.to_numeric(
                    median_source[column], errors="coerce"
                )

        agg_spec = {
            column: "median"
            for column in NUMERIC_COLUMNS
            if column in median_source.columns
        }
        agg_spec["run_index"] = "count"
        median_df = (
            median_source.groupby(["scenario", "algorithm"], as_index=False)
            .agg(agg_spec)
            .rename(columns={"run_index": "run_count"})
        )

    medians_path = out_dir / "summary_medians.csv"
    median_df.to_csv(medians_path, index=False)
    return runs_path, medians_path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Aggregate PDS experiment results")
    parser.add_argument("--raw-root", default="results/raw")
    parser.add_argument("--out-dir", default="results")
    parser.add_argument("--pcap-summary", default="results/pcap_summary.json")
    parser.add_argument(
        "--include-legacy",
        action="store_true",
        help="Include old flat artifacts in summaries and medians",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    runs, medians = aggregate(
        Path(args.raw_root),
        Path(args.out_dir),
        pcap_summary_path=Path(args.pcap_summary),
        include_legacy=args.include_legacy,
    )
    print(f"Saved: {runs}")
    print(f"Saved: {medians}")
