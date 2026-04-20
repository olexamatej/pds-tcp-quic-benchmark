#!/usr/bin/env python3
"""Generate comparison plots from aggregated PDS results."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import pandas as pd

try:
    from analysis.aggregate_results import aggregate
except ImportError:
    from aggregate_results import aggregate  # type: ignore[no-redef]


COLORS = {
    "reno": "#2563eb",
    "cubic": "#16a34a",
    "bbr": "#f59e0b",
    "quic": "#dc2626",
}

MARKERS = {
    "bufferbloat": "^",
    "starlink": "s",
    "wifi": "o",
}


def _save_current_figure(output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    plt.tight_layout()
    with NamedTemporaryFile(
        dir=output_path.parent, suffix=output_path.suffix, delete=False
    ) as tmp_file:
        tmp_path = Path(tmp_file.name)
    try:
        plt.savefig(tmp_path, dpi=300)
        tmp_path.chmod(0o644)
        tmp_path.replace(output_path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink()
    plt.close()
    return output_path


def _load_medians(raw_root: Path, results_dir: Path) -> pd.DataFrame:
    medians_path = results_dir / "summary_medians.csv"
    if not medians_path.exists():
        aggregate(raw_root, results_dir)
    if not medians_path.exists():
        return pd.DataFrame()
    return pd.read_csv(medians_path)


def _load_runs(raw_root: Path, results_dir: Path) -> pd.DataFrame:
    runs_path = results_dir / "summary_runs.csv"
    if not runs_path.exists():
        aggregate(raw_root, results_dir)
    if not runs_path.exists():
        return pd.DataFrame()
    return pd.read_csv(runs_path)


def _bar_by_scenario(
    df: pd.DataFrame,
    value_column: str,
    ylabel: str,
    title: str,
    output_path: Path,
    algorithms: tuple[str, ...] = ("reno", "cubic", "bbr", "quic"),
    yscale: str = "linear",
) -> Path | None:
    if df.empty or value_column not in df.columns:
        return None

    plot_df = df.copy()
    plot_df[value_column] = pd.to_numeric(plot_df[value_column], errors="coerce")
    if plot_df[value_column].dropna().empty:
        return None

    pivot = plot_df.pivot(index="scenario", columns="algorithm", values=value_column)
    columns = [column for column in algorithms if column in pivot]
    if not columns:
        return None
    pivot = pivot[columns]
    if yscale == "log":
        pivot = pivot.mask(pivot <= 0)
        if pivot.dropna(how="all").empty:
            return None

    axis = pivot.plot(
        kind="bar",
        figsize=(11, 5),
        color=[COLORS.get(column, "#6b7280") for column in pivot.columns],
    )
    axis.set_title(title)
    axis.set_xlabel("Scenario")
    axis.set_ylabel(ylabel)
    axis.tick_params(axis="x", rotation=0)
    axis.grid(True, axis="y", alpha=0.3)
    if yscale == "log":
        axis.set_yscale("log")
        axis.grid(True, axis="y", which="minor", alpha=0.15)
    axis.legend(title="Algorithm")
    return _save_current_figure(output_path)


def _boxplot_by_scenario(
    df: pd.DataFrame,
    value_column: str,
    ylabel: str,
    title: str,
    output_path: Path,
    algorithms: tuple[str, ...] = ("reno", "cubic", "bbr", "quic"),
) -> Path | None:
    if df.empty or value_column not in df.columns:
        return None

    plot_df = df.copy()
    plot_df[value_column] = pd.to_numeric(plot_df[value_column], errors="coerce")
    plot_df = plot_df.dropna(subset=[value_column])
    if plot_df.empty:
        return None

    scenarios = sorted(plot_df["scenario"].dropna().unique())
    values = []
    labels = []
    colors = []
    for scenario in scenarios:
        scenario_df = plot_df[plot_df["scenario"] == scenario]
        for algorithm in algorithms:
            series = scenario_df.loc[
                scenario_df["algorithm"] == algorithm, value_column
            ].dropna()
            if series.empty:
                continue
            values.append(series.to_numpy())
            labels.append(f"{scenario}\n{algorithm.upper()}")
            colors.append(COLORS.get(algorithm, "#6b7280"))

    if not values:
        return None

    fig, axis = plt.subplots(figsize=(13, 5))
    boxplot = axis.boxplot(
        values, tick_labels=labels, patch_artist=True, showmeans=True
    )
    for patch, color in zip(boxplot["boxes"], colors):
        patch.set_facecolor(color)
        patch.set_alpha(0.55)
    for median in boxplot["medians"]:
        median.set_color("#111827")
        median.set_linewidth(1.4)

    axis.set_title(title)
    axis.set_xlabel("Scenario / algorithm")
    axis.set_ylabel(ylabel)
    axis.tick_params(axis="x", rotation=0)
    axis.grid(True, axis="y", alpha=0.3)
    return _save_current_figure(output_path)


def _throughput_latency_scatter(
    df: pd.DataFrame,
    output_path: Path,
) -> Path | None:
    required = {"scenario", "algorithm", "throughput_mbps"}
    if df.empty or not required.issubset(df.columns):
        return None

    plot_df = df.copy()
    plot_df["throughput_mbps"] = pd.to_numeric(
        plot_df["throughput_mbps"], errors="coerce"
    )
    if "loaded_rtt_ms_p95" in plot_df.columns:
        plot_df["latency_ms"] = pd.to_numeric(
            plot_df["loaded_rtt_ms_p95"], errors="coerce"
        )
    else:
        plot_df["latency_ms"] = pd.NA
    if "rtt_ms_p95" in plot_df.columns:
        plot_df["latency_ms"] = plot_df["latency_ms"].combine_first(
            pd.to_numeric(plot_df["rtt_ms_p95"], errors="coerce")
        )

    plot_df = plot_df.dropna(subset=["throughput_mbps", "latency_ms"])
    plot_df = plot_df[(plot_df["throughput_mbps"] > 0) & (plot_df["latency_ms"] > 0)]
    if plot_df.empty:
        return None

    fig, axis = plt.subplots(figsize=(10, 6))
    for _, row in plot_df.iterrows():
        axis.scatter(
            row["latency_ms"],
            row["throughput_mbps"],
            color=COLORS.get(row["algorithm"], "#6b7280"),
            marker=MARKERS.get(row["scenario"], "o"),
            s=70,
            alpha=0.8,
            edgecolors="#111827",
            linewidths=0.5,
        )

    axis.set_xscale("log")
    axis.set_yscale("log")
    axis.set_title("Throughput vs Latency Trade-off")
    axis.set_xlabel("Latency p95 (ms, loaded RTT preferred)")
    axis.set_ylabel("Throughput (Mbps)")
    axis.grid(True, which="both", alpha=0.3)

    algorithms = [algorithm for algorithm in COLORS if algorithm in set(plot_df["algorithm"])]
    algorithm_handles = [
        Line2D(
            [0],
            [0],
            marker="o",
            linestyle="None",
            label=algorithm.upper(),
            markerfacecolor=COLORS.get(algorithm, "#6b7280"),
            markeredgecolor="#111827",
            markersize=8,
        )
        for algorithm in algorithms
    ]
    scenarios = [scenario for scenario in MARKERS if scenario in set(plot_df["scenario"])]
    scenario_handles = [
        Line2D(
            [0],
            [0],
            marker=MARKERS.get(scenario, "o"),
            linestyle="None",
            label=scenario,
            markerfacecolor="#ffffff",
            markeredgecolor="#111827",
            markersize=8,
        )
        for scenario in scenarios
    ]
    algorithm_legend = axis.legend(
        handles=algorithm_handles, title="Algorithm", loc="upper right"
    )
    axis.add_artist(algorithm_legend)
    axis.legend(handles=scenario_handles, title="Scenario", loc="lower left")
    return _save_current_figure(output_path)


def _tcp_retransmission_scatter(
    df: pd.DataFrame,
    output_path: Path,
) -> Path | None:
    required = {"scenario", "algorithm", "throughput_mbps", "retransmission_ratio"}
    if df.empty or not required.issubset(df.columns):
        return None

    plot_df = df.copy()
    plot_df = plot_df[plot_df["algorithm"].isin(("reno", "cubic", "bbr"))]
    plot_df["throughput_mbps"] = pd.to_numeric(
        plot_df["throughput_mbps"], errors="coerce"
    )
    plot_df["retransmission_ratio"] = pd.to_numeric(
        plot_df["retransmission_ratio"], errors="coerce"
    )
    plot_df = plot_df.dropna(subset=["throughput_mbps", "retransmission_ratio"])
    if plot_df.empty:
        return None

    fig, axis = plt.subplots(figsize=(10, 6))
    for _, row in plot_df.iterrows():
        axis.scatter(
            row["retransmission_ratio"] * 100.0,
            row["throughput_mbps"],
            color=COLORS.get(row["algorithm"], "#6b7280"),
            marker=MARKERS.get(row["scenario"], "o"),
            s=70,
            alpha=0.8,
            edgecolors="#111827",
            linewidths=0.5,
        )

    axis.set_title("TCP Throughput vs Retransmissions")
    axis.set_xlabel("Retransmission ratio (%)")
    axis.set_ylabel("Throughput (Mbps)")
    axis.grid(True, alpha=0.3)
    algorithms = [algorithm for algorithm in COLORS if algorithm in set(plot_df["algorithm"])]
    algorithm_handles = [
        Line2D(
            [0],
            [0],
            marker="o",
            linestyle="None",
            label=algorithm.upper(),
            markerfacecolor=COLORS.get(algorithm, "#6b7280"),
            markeredgecolor="#111827",
            markersize=8,
        )
        for algorithm in algorithms
    ]
    scenarios = [scenario for scenario in MARKERS if scenario in set(plot_df["scenario"])]
    scenario_handles = [
        Line2D(
            [0],
            [0],
            marker=MARKERS.get(scenario, "o"),
            linestyle="None",
            label=scenario,
            markerfacecolor="#ffffff",
            markeredgecolor="#111827",
            markersize=8,
        )
        for scenario in scenarios
    ]
    algorithm_legend = axis.legend(
        handles=algorithm_handles, title="Algorithm", loc="upper right"
    )
    axis.add_artist(algorithm_legend)
    axis.legend(handles=scenario_handles, title="Scenario", loc="lower right")
    return _save_current_figure(output_path)


def plot_all(raw_root: Path, results_dir: Path, output_root: Path) -> list[Path]:
    df = _load_medians(raw_root, results_dir)
    runs_df = _load_runs(raw_root, results_dir)
    output_root.mkdir(parents=True, exist_ok=True)

    specs = [
        (
            "throughput_mbps",
            "Throughput (Mbps)",
            "Median Throughput by Scenario",
            output_root / "throughput_median.png",
            ("reno", "cubic", "bbr", "quic"),
            "linear",
        ),
        (
            "throughput_mbps",
            "Throughput (Mbps, log scale)",
            "Median Throughput by Scenario (Log Scale)",
            output_root / "throughput_median_log.png",
            ("reno", "cubic", "bbr", "quic"),
            "log",
        ),
        (
            "throughput_mbps",
            "Throughput (Mbps)",
            "Median Throughput by Scenario (BBR excluded)",
            output_root / "throughput_median_without_bbr.png",
            ("reno", "cubic", "quic"),
            "linear",
        ),
        (
            "goodput_mbps",
            "Goodput (Mbps)",
            "Median Application Goodput by Scenario",
            output_root / "goodput_median.png",
            ("reno", "cubic", "bbr", "quic"),
            "linear",
        ),
        (
            "goodput_ratio",
            "Goodput ratio",
            "Delivered-to-Sent Goodput Ratio",
            output_root / "goodput_ratio.png",
            ("reno", "cubic", "bbr", "quic"),
            "linear",
        ),
        (
            "recovery_time_s",
            "Recovery time (s)",
            "Median Recovery Time to 90% Baseline",
            output_root / "recovery_time_median.png",
            ("reno", "cubic", "bbr", "quic"),
            "linear",
        ),
        (
            "loaded_rtt_ms_avg",
            "Loaded RTT avg (ms)",
            "Average Latency Under Load",
            output_root / "latency_under_load_avg.png",
            ("reno", "cubic", "bbr", "quic"),
            "linear",
        ),
        (
            "loaded_rtt_ms_p95",
            "Loaded RTT p95 (ms)",
            "Latency Under Load",
            output_root / "latency_under_load_p95.png",
            ("reno", "cubic", "bbr", "quic"),
            "linear",
        ),
        (
            "loaded_rtt_ms_p95",
            "Loaded RTT p95 (ms, log scale)",
            "Latency Under Load (Log Scale)",
            output_root / "latency_under_load_p95_log.png",
            ("reno", "cubic", "bbr", "quic"),
            "log",
        ),
        (
            "loaded_rtt_ms_max",
            "Loaded RTT max (ms)",
            "Maximum Loaded RTT",
            output_root / "latency_under_load_max.png",
            ("reno", "cubic", "bbr", "quic"),
            "linear",
        ),
        (
            "loaded_rtt_ms_std",
            "Loaded RTT std dev (ms)",
            "Loaded RTT Jitter",
            output_root / "loaded_rtt_jitter_std.png",
            ("reno", "cubic", "bbr", "quic"),
            "linear",
        ),
        (
            "ping_loss_ratio",
            "Ping loss ratio",
            "ICMP Loss During Transfer",
            output_root / "ping_loss_ratio.png",
            ("reno", "cubic", "bbr", "quic"),
            "linear",
        ),
        (
            "retransmission_ratio",
            "Retransmission ratio",
            "TCP Retransmission Ratio",
            output_root / "tcp_retransmission_ratio.png",
            ("reno", "cubic", "bbr"),
            "linear",
        ),
        (
            "rtt_ms_avg",
            "TCP RTT avg (ms)",
            "Average TCP RTT from PCAP",
            output_root / "tcp_rtt_avg.png",
            ("reno", "cubic", "bbr"),
            "linear",
        ),
        (
            "rtt_ms_p95",
            "TCP RTT p95 (ms)",
            "TCP RTT from PCAP",
            output_root / "tcp_rtt_p95.png",
            ("reno", "cubic", "bbr"),
            "linear",
        ),
        (
            "rtt_ms_std",
            "TCP RTT std dev (ms)",
            "TCP RTT Jitter from PCAP",
            output_root / "tcp_rtt_jitter_std.png",
            ("reno", "cubic", "bbr"),
            "linear",
        ),
        (
            "cwnd_avg",
            "Average CWND (packets)",
            "Average TCP CWND",
            output_root / "tcp_cwnd_avg.png",
            ("reno", "cubic", "bbr"),
            "linear",
        ),
        (
            "cwnd_max",
            "Max CWND (packets)",
            "Maximum TCP CWND",
            output_root / "tcp_cwnd_max.png",
            ("reno", "cubic", "bbr"),
            "linear",
        ),
        (
            "cwnd_max",
            "Max CWND (packets, log scale)",
            "Maximum TCP CWND (Log Scale)",
            output_root / "tcp_cwnd_max_log.png",
            ("reno", "cubic", "bbr"),
            "log",
        ),
    ]

    outputs = []
    for value_column, ylabel, title, output_path, algorithms, yscale in specs:
        generated = _bar_by_scenario(
            df,
            value_column,
            ylabel,
            title,
            output_path,
            algorithms=algorithms,
            yscale=yscale,
        )
        if generated is not None:
            outputs.append(generated)

    for generated in [
        _boxplot_by_scenario(
            runs_df,
            "throughput_mbps",
            "Throughput (Mbps)",
            "Run-to-Run Throughput Distribution",
            output_root / "throughput_runs_boxplot.png",
        ),
        _throughput_latency_scatter(
            df,
            output_root / "throughput_vs_latency.png",
        ),
        _tcp_retransmission_scatter(
            df,
            output_root / "tcp_throughput_vs_retransmission.png",
        ),
    ]:
        if generated is not None:
            outputs.append(generated)
    return outputs


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate PDS result plots")
    parser.add_argument("--raw-root", default="results/raw")
    parser.add_argument("--results-dir", default="results")
    parser.add_argument("--output-root", default="results/plots")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    generated = plot_all(
        raw_root=Path(args.raw_root),
        results_dir=Path(args.results_dir),
        output_root=Path(args.output_root),
    )
    if not generated:
        print("No result plots generated.")
    else:
        for path in generated:
            print(f"Generated: {path}")
