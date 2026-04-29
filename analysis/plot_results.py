#!/usr/bin/env python3
"""Generate comparison and scenario timeline plots from PDS results."""

from __future__ import annotations

import argparse
import math
import os
from pathlib import Path
import subprocess
from tempfile import NamedTemporaryFile

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import pandas as pd

try:
    from analysis.aggregate_results import aggregate
    from analysis.results_loader import iter_runs, load_json
except ImportError:
    from aggregate_results import aggregate  # type: ignore[no-redef]
    from results_loader import iter_runs, load_json  # type: ignore[no-redef]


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

ALGORITHMS = ("reno", "cubic", "bbr", "quic")
TCP_ALGORITHMS = ("reno", "cubic", "bbr")
THROUGHPUT_BIN_SECONDS = 1.0
TCP_BULK_PORT = 5201
QUIC_PORT = 4433
TIMELINE_SMOOTH_WINDOW = 5
TIMELINE_DISPLAY_XMAX = {
    "starlink": 90.0,
    "bufferbloat": 90.0,
}
TIMELINE_SPLIT_BBR_SCENARIOS = {"starlink", "wifi"}
TIMELINE_THROUGHPUT_YMIN = {
    "bufferbloat": 4.0,
}
TIMELINE_BBR_YLIMS = {
    "starlink": (0.0, 60.0),
    "wifi": (20.0, 55.0),
}
TIMELINE_RTT_SMOOTH_WINDOW = {
    "starlink": 5,
}
TIMELINE_RTT_XLIMS = {
    "wifi": (25.0, 75.0),
}
TIMELINE_RTT_YLIMS = {
    "starlink": (450.0, 900.0),
    "wifi": (14.0, 65.0),
}
LINESTYLES = {
    "reno": "-",
    "cubic": "--",
    "bbr": "-.",
    "quic": ":",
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


def _remove_stale_output(output_path: Path) -> None:
    if output_path.exists():
        output_path.unlink()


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


def _summary_prefix(df: pd.DataFrame) -> str:
    if df.empty or "run_count" not in df.columns:
        return "Median"
    run_count = pd.to_numeric(df["run_count"], errors="coerce").dropna()
    if not run_count.empty and (run_count <= 1).all():
        return "Current Run"
    return "Median"


def _bar_by_scenario(
    df: pd.DataFrame,
    value_column: str,
    ylabel: str,
    title: str,
    output_path: Path,
    algorithms: tuple[str, ...] = ALGORITHMS,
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


def _format_recovery_label(value_s: float) -> str:
    if value_s <= 0:
        return "0 ms"
    if value_s < 0.01:
        return f"{value_s * 1000.0:.1f} ms"
    if value_s < 1.0:
        return f"{value_s * 1000.0:.0f} ms"
    return f"{value_s:.1f} s"


def _recovery_time_plot(
    df: pd.DataFrame,
    output_path: Path,
    algorithms: tuple[str, ...] = ALGORITHMS,
) -> Path | None:
    if df.empty or "recovery_time_s" not in df.columns:
        return None

    plot_df = df.copy()
    plot_df["recovery_time_s"] = pd.to_numeric(
        plot_df["recovery_time_s"], errors="coerce"
    )
    plot_df = plot_df.dropna(subset=["recovery_time_s"])
    if plot_df.empty:
        return None

    pivot = plot_df.pivot(
        index="scenario", columns="algorithm", values="recovery_time_s"
    )
    columns = [column for column in algorithms if column in pivot]
    if not columns:
        return None
    pivot = pivot[columns]

    scenarios = list(pivot.index)
    x_positions = list(range(len(scenarios)))
    bar_width = 0.18
    zoom_top_ms = 200.0
    full_max_s = float(pivot.max().max())

    fig, (main_axis, zoom_axis) = plt.subplots(
        2,
        1,
        figsize=(11, 8),
        sharex=True,
        gridspec_kw={"height_ratios": [1.0, 0.9]},
    )

    full_values: list[float] = []
    for index, algorithm in enumerate(columns):
        offset = (index - (len(columns) - 1) / 2.0) * bar_width
        positions = [x + offset for x in x_positions]
        values_s = (
            pd.to_numeric(pivot[algorithm], errors="coerce")
            .astype(float)
            .tolist()
        )

        main_heights = [0.0 if pd.isna(value) else value for value in values_s]
        bars = main_axis.bar(
            positions,
            main_heights,
            width=bar_width,
            color=COLORS.get(algorithm, "#6b7280"),
            label=algorithm,
        )

        for bar, value_s, position in zip(bars, values_s, positions):
            if pd.isna(value_s):
                bar.set_visible(False)
                continue

            full_values.append(float(value_s))
            value_ms = float(value_s) * 1000.0

            if value_ms <= zoom_top_ms + 1e-9:
                zoom_axis.bar(
                    position,
                    value_ms,
                    width=bar_width,
                    color=COLORS.get(algorithm, "#6b7280"),
                )
                text_y = max(value_ms, 0.0) + zoom_top_ms * 0.025
                zoom_axis.text(
                    position,
                    text_y,
                    _format_recovery_label(float(value_s)),
                    rotation=90,
                    ha="center",
                    va="bottom",
                    fontsize="x-small",
                    color="#111827",
                )
            else:
                main_axis.text(
                    position,
                    float(value_s) + max(full_max_s, 0.1) * 0.03,
                    _format_recovery_label(float(value_s)),
                    rotation=90,
                    ha="center",
                    va="bottom",
                    fontsize="x-small",
                    color="#111827",
                )

            if value_s <= 0:
                zoom_axis.plot(
                    [position],
                    [0.0],
                    marker="_",
                    markersize=10,
                    color=COLORS.get(algorithm, "#6b7280"),
                )

    main_axis.set_title("Current Run Recovery Time to 90% Baseline")
    main_axis.set_ylabel("Recovery time (s)")
    main_axis.set_ylim(0, max(max(full_values, default=0.0) * 1.18, 0.25))
    main_axis.grid(True, axis="y", alpha=0.3)
    main_axis.legend(title="Algorithm")

    zoom_axis.set_ylabel("Recovery time (ms)")
    zoom_axis.set_xlabel("Scenario")
    zoom_axis.set_ylim(0, zoom_top_ms)
    zoom_axis.grid(True, axis="y", alpha=0.3)
    zoom_axis.set_xticks(x_positions, scenarios)

    return _save_current_figure(output_path)


def _boxplot_by_scenario(
    df: pd.DataFrame,
    value_column: str,
    ylabel: str,
    title: str,
    output_path: Path,
    algorithms: tuple[str, ...] = ALGORITHMS,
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
    multi_run_present = False
    for scenario in scenarios:
        scenario_df = plot_df[plot_df["scenario"] == scenario]
        for algorithm in algorithms:
            series = scenario_df.loc[
                scenario_df["algorithm"] == algorithm, value_column
            ].dropna()
            if series.empty:
                continue
            multi_run_present = multi_run_present or len(series) > 1
            values.append(series.to_numpy())
            labels.append(f"{scenario}\n{algorithm.upper()}")
            colors.append(COLORS.get(algorithm, "#6b7280"))

    if not values or not multi_run_present:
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


def _tcp_retransmission_scatter(
    df: pd.DataFrame,
    output_path: Path,
) -> Path | None:
    required = {"scenario", "algorithm", "throughput_mbps", "retransmission_ratio"}
    if df.empty or not required.issubset(df.columns):
        return None

    plot_df = df.copy()
    plot_df = plot_df[plot_df["algorithm"].isin(TCP_ALGORITHMS)]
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
        for algorithm in TCP_ALGORITHMS
        if algorithm in set(plot_df["algorithm"])
    ]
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
        for scenario in MARKERS
        if scenario in set(plot_df["scenario"])
    ]
    algorithm_legend = axis.legend(
        handles=algorithm_handles, title="Algorithm", loc="upper right"
    )
    axis.add_artist(algorithm_legend)
    axis.legend(handles=scenario_handles, title="Scenario", loc="lower right")
    return _save_current_figure(output_path)


def _run_duration_seconds(run) -> float | None:
    metadata = load_json(run.metadata_json)
    if metadata:
        value = metadata.get("duration_s")
        try:
            return float(value) if value is not None else None
        except (TypeError, ValueError):
            pass

    payload = load_json(run.result_json)
    if not payload:
        return None

    value = payload.get("duration_s")
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _clip_series(data: pd.DataFrame, time_column: str, run) -> pd.DataFrame:
    if data.empty or time_column not in data.columns:
        return data

    duration = _run_duration_seconds(run)
    if duration is None:
        return data
    return data[data[time_column] <= duration].copy()


def _clip_series_to_xmax(
    data: pd.DataFrame,
    time_column: str,
    x_max: float | None,
) -> pd.DataFrame:
    if data.empty or time_column not in data.columns or x_max is None:
        return data
    return data[data[time_column] <= x_max].copy()


def _smooth_time_series(
    data: pd.DataFrame,
    value_column: str,
    window: int = TIMELINE_SMOOTH_WINDOW,
    method: str = "mean",
) -> pd.DataFrame:
    if data.empty or value_column not in data.columns or window <= 1:
        return data

    smoothed = data.copy()
    numeric_values = pd.to_numeric(smoothed[value_column], errors="coerce")
    roller = numeric_values.rolling(window=window, min_periods=1)
    if method == "median":
        smoothed[value_column] = roller.median()
    else:
        smoothed[value_column] = roller.mean()
    return smoothed.dropna(subset=[value_column])


def _cropped_title_suffix(run, display_xmax: float | None) -> str:
    if display_xmax is None:
        return ""

    duration = _run_duration_seconds(run)
    if duration is None or duration <= display_xmax + 0.5:
        return ""

    return f", first {display_xmax:g}s of {duration:g}s run"


def _extract_tcp_throughput_series_from_pcap(run) -> pd.DataFrame:
    if run.pcap is None or not run.pcap.exists():
        return pd.DataFrame()

    command = [
        "tshark",
        "-r",
        str(run.pcap),
        "-Y",
        (
            f"tcp.dstport == {TCP_BULK_PORT} && tcp.len > 0 "
            "&& ip.dst == 10.67.2.2 && sll.pkttype == 4"
        ),
        "-T",
        "fields",
        "-e",
        "frame.time_relative",
        "-e",
        "tcp.len",
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0 or not result.stdout.strip():
        return pd.DataFrame()

    rows = []
    for line in result.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) != 2:
            continue
        try:
            rows.append(
                {
                    "time_s": float(parts[0]),
                    "payload_bytes": float(parts[1]),
                }
            )
        except ValueError:
            continue

    if not rows:
        return pd.DataFrame()

    data = pd.DataFrame(rows)
    data["time_bin"] = (data["time_s"] // THROUGHPUT_BIN_SECONDS).astype(int)
    grouped = data.groupby("time_bin", as_index=False).agg(
        payload_bytes=("payload_bytes", "sum")
    )

    duration = _run_duration_seconds(run)
    if duration is not None and duration > 0:
        max_bin = max(0, math.ceil(duration / THROUGHPUT_BIN_SECONDS) - 1)
    else:
        max_bin = int(grouped["time_bin"].max())

    full_bins = pd.DataFrame({"time_bin": range(max_bin + 1)})
    grouped = full_bins.merge(grouped, on="time_bin", how="left").fillna(
        {"payload_bytes": 0.0}
    )
    grouped["time_s"] = (grouped["time_bin"] + 1) * THROUGHPUT_BIN_SECONDS
    grouped["throughput_mbps"] = (
        grouped["payload_bytes"] * 8.0 / THROUGHPUT_BIN_SECONDS / 1_000_000.0
    )
    return grouped[["time_s", "throughput_mbps"]]


def _extract_quic_throughput_series_from_pcap(run) -> pd.DataFrame:
    if run.pcap is None or not run.pcap.exists():
        return pd.DataFrame()

    command = [
        "tshark",
        "-r",
        str(run.pcap),
        "-Y",
        (
            f"udp.dstport == {QUIC_PORT} && udp.length > 8 "
            "&& ip.dst == 10.67.2.2 && sll.pkttype == 4"
        ),
        "-T",
        "fields",
        "-e",
        "frame.time_relative",
        "-e",
        "udp.length",
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0 or not result.stdout.strip():
        return pd.DataFrame()

    rows = []
    for line in result.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) != 2:
            continue
        try:
            udp_length = float(parts[1])
            payload_bytes = max(udp_length - 8.0, 0.0)
            rows.append(
                {
                    "time_s": float(parts[0]),
                    "payload_bytes": payload_bytes,
                }
            )
        except ValueError:
            continue

    if not rows:
        return pd.DataFrame()

    data = pd.DataFrame(rows)
    data["time_bin"] = (data["time_s"] // THROUGHPUT_BIN_SECONDS).astype(int)
    grouped = data.groupby("time_bin", as_index=False).agg(
        payload_bytes=("payload_bytes", "sum")
    )

    duration = _run_duration_seconds(run)
    if duration is not None and duration > 0:
        max_bin = max(0, math.ceil(duration / THROUGHPUT_BIN_SECONDS) - 1)
    else:
        max_bin = int(grouped["time_bin"].max())

    full_bins = pd.DataFrame({"time_bin": range(max_bin + 1)})
    grouped = full_bins.merge(grouped, on="time_bin", how="left").fillna(
        {"payload_bytes": 0.0}
    )
    grouped["time_s"] = (grouped["time_bin"] + 1) * THROUGHPUT_BIN_SECONDS
    grouped["throughput_mbps"] = (
        grouped["payload_bytes"] * 8.0 / THROUGHPUT_BIN_SECONDS / 1_000_000.0
    )
    return grouped[["time_s", "throughput_mbps"]]


def _extract_throughput_series(run) -> pd.DataFrame:
    if run.algorithm in TCP_ALGORITHMS:
        pcap_series = _extract_tcp_throughput_series_from_pcap(run)
        if not pcap_series.empty:
            return pcap_series
    elif run.algorithm == "quic":
        pcap_series = _extract_quic_throughput_series_from_pcap(run)
        if not pcap_series.empty:
            return pcap_series

    payload = load_json(run.result_json)
    if not payload:
        return pd.DataFrame()

    rows = []
    if run.algorithm == "quic":
        intervals = payload.get("intervals", [])
        for interval in intervals:
            end_time = interval.get("end")
            bits_per_second = interval.get("bits_per_second")
            if end_time is None or bits_per_second is None:
                continue
            rows.append(
                {
                    "time_s": float(end_time),
                    "throughput_mbps": float(bits_per_second) / 1_000_000.0,
                }
            )
    else:
        for interval in payload.get("intervals", []):
            summary = interval.get("sum")
            if not summary:
                streams = interval.get("streams", [])
                summary = streams[0] if streams else None
            if not summary:
                continue
            end_time = summary.get("end")
            bits_per_second = summary.get("bits_per_second")
            if end_time is None or bits_per_second is None:
                continue
            rows.append(
                {
                    "time_s": float(end_time),
                    "throughput_mbps": float(bits_per_second) / 1_000_000.0,
                }
            )

    if not rows:
        return pd.DataFrame()
    return _clip_series(
        pd.DataFrame(rows).sort_values("time_s"),
        "time_s",
        run,
    )


def _extract_ping_series(run) -> pd.DataFrame:
    if run.ping_csv is None or not run.ping_csv.exists():
        return pd.DataFrame()

    data = pd.read_csv(run.ping_csv)
    required = {"relative_time_s", "rtt_ms"}
    if not required.issubset(data.columns):
        return pd.DataFrame()

    data["relative_time_s"] = pd.to_numeric(data["relative_time_s"], errors="coerce")
    data["rtt_ms"] = pd.to_numeric(data["rtt_ms"], errors="coerce")
    data = data.dropna(subset=["relative_time_s", "rtt_ms"])
    if data.empty:
        return data
    return _clip_series(data.sort_values("relative_time_s"), "relative_time_s", run)


def _loss_probe_second(run) -> float | None:
    metadata = load_json(run.metadata_json)
    if metadata:
        value = metadata.get("loss_burst_second")
        try:
            return float(value) if value is not None else None
        except (TypeError, ValueError):
            pass

    payload = load_json(run.result_json)
    if payload:
        metrics = payload.get("pds_metrics", {})
        value = metrics.get("loss_probe_second")
        try:
            return float(value) if value is not None else None
        except (TypeError, ValueError):
            return None
    return None


def _scenario_timeline_plot(
    run_group: list,
    output_path: Path,
) -> Path | None:
    if not run_group:
        return None

    scenario = run_group[0].scenario
    run_id = run_group[0].run_id
    display_xmax = TIMELINE_DISPLAY_XMAX.get(scenario)
    run_duration = _run_duration_seconds(run_group[0])
    throughput_xmax = display_xmax if display_xmax is not None else run_duration
    split_bbr_panel = scenario in TIMELINE_SPLIT_BBR_SCENARIOS
    share_x = scenario != "wifi"

    if split_bbr_panel:
        fig, axes = plt.subplots(
            3,
            1,
            figsize=(12, 10),
            sharex=share_x,
            gridspec_kw={"height_ratios": [1.0, 0.75, 1.1]},
        )
        bbr_axis, zoom_axis, latency_axis = axes
    else:
        fig, axes = plt.subplots(
            2,
            1,
            figsize=(12, 8),
            sharex=True,
            gridspec_kw={"height_ratios": [1, 1.1]},
        )
        throughput_axis, latency_axis = axes
        zoom_axis = None
        bbr_axis = None

    throughput_by_algorithm: dict[str, pd.DataFrame] = {}
    latency_by_algorithm: dict[str, pd.DataFrame] = {}
    plotted = False
    for algorithm in ALGORITHMS:
        run = next((item for item in run_group if item.algorithm == algorithm), None)
        if run is None:
            continue

        throughput = _smooth_time_series(
            _clip_series_to_xmax(
                _extract_throughput_series(run),
                "time_s",
                display_xmax,
            ),
            "throughput_mbps",
        )
        throughput_by_algorithm[algorithm] = throughput
        if not throughput.empty:
            if split_bbr_panel:
                target_axis = bbr_axis if algorithm == "bbr" else zoom_axis
            else:
                target_axis = throughput_axis

            if target_axis is not None:
                target_axis.plot(
                    throughput["time_s"],
                    throughput["throughput_mbps"],
                    color=COLORS.get(algorithm, "#6b7280"),
                    linewidth=1.8,
                    label=algorithm.upper(),
                )
            plotted = True

        latency = _clip_series_to_xmax(
            _extract_ping_series(run),
            "relative_time_s",
            display_xmax,
        )
        latency = _smooth_time_series(
            latency,
            "rtt_ms",
            window=TIMELINE_RTT_SMOOTH_WINDOW.get(scenario, 1),
            method="median",
        )
        latency_by_algorithm[algorithm] = latency
        if not latency.empty:
            latency_axis.plot(
                latency["relative_time_s"],
                latency["rtt_ms"],
                color=COLORS.get(algorithm, "#6b7280"),
                linewidth=2.0,
                linestyle=LINESTYLES.get(algorithm, "-"),
                alpha=0.95,
            )
            plotted = True

    if not plotted:
        return None

    if split_bbr_panel and bbr_axis is not None:
        bbr_series = throughput_by_algorithm.get("bbr", pd.DataFrame())
        bbr_axis.set_ylabel("BBR\nthroughput\n(Mbps)")
        bbr_axis.grid(True, alpha=0.3)
        if scenario in TIMELINE_BBR_YLIMS:
            bbr_axis.set_ylim(*TIMELINE_BBR_YLIMS[scenario])
        else:
            bbr_axis.set_ylim(bottom=0)
        if not bbr_series.empty:
            bbr_axis.legend(loc="upper right")
        if throughput_xmax is not None:
            bbr_axis.set_xlim(0, throughput_xmax)

    if zoom_axis is not None:
        low_rate_algorithms = tuple(
            algorithm
            for algorithm in ALGORITHMS
            if algorithm != "bbr"
        )
        low_rate_maxima = [
            float(series["throughput_mbps"].max())
            for algorithm, series in throughput_by_algorithm.items()
            if algorithm in low_rate_algorithms
            and not series.empty
            and series["throughput_mbps"].notna().any()
        ]
        zoom_top = max(max(low_rate_maxima, default=0.0) * 1.35, 0.4)

        zoom_axis.set_ylabel("Low-rate\nthroughput\n(Mbps)")
        zoom_axis.set_ylim(0, zoom_top)
        zoom_axis.grid(True, alpha=0.3)
        if any(
            not throughput_by_algorithm.get(algorithm, pd.DataFrame()).empty
            for algorithm in low_rate_algorithms
        ):
            zoom_axis.legend(loc="upper right", ncol=3)
        if throughput_xmax is not None:
            zoom_axis.set_xlim(0, throughput_xmax)

    loss_second = next(
        (
            value
            for value in (_loss_probe_second(run) for run in run_group)
            if value is not None
        ),
        None,
    )
    if loss_second is not None:
        axis_group = axes if isinstance(axes, (list, tuple)) else axes.ravel()
        for axis in axis_group:
            axis.axvline(
                loss_second,
                color="#6b7280",
                linestyle="--",
                linewidth=1.2,
                alpha=0.8,
            )

    title_axis = bbr_axis if split_bbr_panel else throughput_axis
    title_axis.set_title(
        "Scenario Timeline - "
        f"{scenario} - {run_id} (throughput and end-to-end RTT"
        f"{_cropped_title_suffix(run_group[0], display_xmax)})"
    )

    if not split_bbr_panel:
        throughput_axis.set_ylabel("Throughput (Mbps)")
        throughput_axis.set_ylim(bottom=TIMELINE_THROUGHPUT_YMIN.get(scenario, 0.0))
        throughput_axis.grid(True, alpha=0.3)
        throughput_axis.legend(loc="upper right")

    latency_axis.set_ylabel("End-to-end RTT (ms)")
    if scenario in TIMELINE_RTT_YLIMS:
        latency_axis.set_ylim(*TIMELINE_RTT_YLIMS[scenario])
    else:
        latency_axis.set_ylim(bottom=0)
    latency_axis.grid(True, alpha=0.3)

    axis_group = axes if isinstance(axes, (list, tuple)) else axes.ravel()
    if not split_bbr_panel and throughput_xmax is not None:
        throughput_axis.set_xlim(0, throughput_xmax)

    if scenario in TIMELINE_RTT_XLIMS:
        latency_axis.set_xlim(*TIMELINE_RTT_XLIMS[scenario])
    elif throughput_xmax is not None:
        latency_axis.set_xlim(0, throughput_xmax)

    if share_x:
        latency_axis.set_xlabel("Time (seconds)")
    else:
        if bbr_axis is not None:
            bbr_axis.tick_params(labelbottom=False)
        if zoom_axis is not None:
            zoom_axis.set_xlabel("Time (seconds)")
        latency_axis.set_xlabel("Time (seconds)")

    return _save_current_figure(output_path)


def plot_all(raw_root: Path, results_dir: Path, output_root: Path) -> list[Path]:
    df = _load_medians(raw_root, results_dir)
    runs_df = _load_runs(raw_root, results_dir)
    output_root.mkdir(parents=True, exist_ok=True)

    summary_prefix = _summary_prefix(df)
    specs = [
        (
            "throughput_mbps",
            "Throughput (Mbps)",
            f"{summary_prefix} Throughput by Scenario",
            output_root / "throughput_median.png",
            ALGORITHMS,
            "linear",
        ),
        (
            "throughput_mbps",
            "Throughput (Mbps, log scale)",
            f"{summary_prefix} Throughput by Scenario (Log Scale)",
            output_root / "throughput_median_log.png",
            ALGORITHMS,
            "log",
        ),
        (
            "throughput_mbps",
            "Throughput (Mbps)",
            f"{summary_prefix} Throughput by Scenario (BBR excluded)",
            output_root / "throughput_median_without_bbr.png",
            ("reno", "cubic", "quic"),
            "linear",
        ),
        (
            "goodput_mbps",
            "Goodput (Mbps)",
            f"{summary_prefix} Application Goodput by Scenario",
            output_root / "goodput_median.png",
            ALGORITHMS,
            "linear",
        ),
        (
            "goodput_ratio",
            "Goodput ratio",
            "Delivered-to-Sent Goodput Ratio",
            output_root / "goodput_ratio.png",
            ALGORITHMS,
            "linear",
        ),
        (
            "recovery_time_s",
            "Recovery time (s)",
            f"{summary_prefix} Recovery Time to 90% Baseline",
            output_root / "recovery_time_median.png",
            ALGORITHMS,
            "linear",
        ),
        (
            "loaded_rtt_ms_avg",
            "End-to-end RTT avg (ms)",
            "Average End-to-End RTT Under Load",
            output_root / "latency_under_load_avg.png",
            ALGORITHMS,
            "linear",
        ),
        (
            "loaded_rtt_ms_p95",
            "End-to-end RTT p95 (ms)",
            "End-to-End RTT Under Load",
            output_root / "latency_under_load_p95.png",
            ALGORITHMS,
            "linear",
        ),
        (
            "loaded_rtt_ms_p95",
            "End-to-end RTT p95 (ms, log scale)",
            "End-to-End RTT Under Load (Log Scale)",
            output_root / "latency_under_load_p95_log.png",
            ALGORITHMS,
            "log",
        ),
        (
            "loaded_rtt_ms_max",
            "End-to-end RTT max (ms)",
            "Maximum End-to-End RTT Under Load",
            output_root / "latency_under_load_max.png",
            ALGORITHMS,
            "linear",
        ),
        (
            "loaded_rtt_ms_std",
            "RTT std dev (ms)",
            "End-to-End RTT Variation Under Load",
            output_root / "loaded_rtt_jitter_std.png",
            ALGORITHMS,
            "linear",
        ),
        (
            "ping_loss_ratio",
            "Ping loss ratio",
            "ICMP Loss During Transfer",
            output_root / "ping_loss_ratio.png",
            ALGORITHMS,
            "linear",
        ),
        (
            "retransmission_ratio",
            "Retransmission ratio",
            "TCP Retransmission Ratio",
            output_root / "tcp_retransmission_ratio.png",
            TCP_ALGORITHMS,
            "linear",
        ),
        (
            "rtt_ms_avg",
            "TCP RTT avg (ms)",
            "Average TCP RTT from PCAP",
            output_root / "tcp_rtt_avg.png",
            TCP_ALGORITHMS,
            "linear",
        ),
        (
            "rtt_ms_p95",
            "TCP RTT p95 (ms, log scale)",
            "TCP RTT from PCAP (Log Scale)",
            output_root / "tcp_rtt_p95.png",
            TCP_ALGORITHMS,
            "log",
        ),
        (
            "rtt_ms_std",
            "TCP RTT std dev (ms)",
            "TCP RTT Variation from PCAP",
            output_root / "tcp_rtt_jitter_std.png",
            TCP_ALGORITHMS,
            "linear",
        ),
        (
            "cwnd_avg",
            "Average CWND (segments)",
            "Average TCP CWND",
            output_root / "tcp_cwnd_avg.png",
            TCP_ALGORITHMS,
            "linear",
        ),
        (
            "cwnd_max",
            "Max CWND (segments)",
            "Maximum TCP CWND",
            output_root / "tcp_cwnd_max.png",
            TCP_ALGORITHMS,
            "linear",
        ),
        (
            "cwnd_max",
            "Max CWND (segments, log scale)",
            "Maximum TCP CWND (Log Scale)",
            output_root / "tcp_cwnd_max_log.png",
            TCP_ALGORITHMS,
            "log",
        ),
    ]

    outputs: list[Path] = []
    for value_column, ylabel, title, output_path, algorithms, yscale in specs:
        if value_column == "recovery_time_s":
            generated = _recovery_time_plot(
                df,
                output_path,
                algorithms=algorithms,
            )
        else:
            generated = _bar_by_scenario(
                df,
                value_column,
                ylabel,
                title,
                output_path,
                algorithms=algorithms,
                yscale=yscale,
            )
        if generated is None:
            _remove_stale_output(output_path)
        else:
            outputs.append(generated)

    boxplot_output = output_root / "throughput_runs_boxplot.png"
    boxplot = _boxplot_by_scenario(
        runs_df,
        "throughput_mbps",
        "Throughput (Mbps)",
        "Run-to-Run Throughput Distribution",
        boxplot_output,
    )
    if boxplot is None:
        _remove_stale_output(boxplot_output)
    else:
        outputs.append(boxplot)

    retrans_scatter_output = output_root / "tcp_throughput_vs_retransmission.png"
    retrans_scatter = _tcp_retransmission_scatter(df, retrans_scatter_output)
    if retrans_scatter is None:
        _remove_stale_output(retrans_scatter_output)
    else:
        outputs.append(retrans_scatter)

    _remove_stale_output(output_root / "throughput_vs_latency.png")

    raw_runs = iter_runs(raw_root)
    timeline_expected: set[Path] = set()
    for scenario in sorted({run.scenario for run in raw_runs}):
        scenario_runs = [run for run in raw_runs if run.scenario == scenario]
        run_ids = sorted({run.run_id for run in scenario_runs}, key=lambda item: item)
        for run_id in run_ids:
            output_path = output_root / f"scenario_timeline_{scenario}_{run_id}.png"
            timeline_expected.add(output_path)
            run_group = [
                run
                for run in scenario_runs
                if run.run_id == run_id and run.algorithm in ALGORITHMS
            ]
            generated = _scenario_timeline_plot(run_group, output_path)
            if generated is None:
                _remove_stale_output(output_path)
            else:
                outputs.append(generated)

    for stale_output in output_root.glob("scenario_timeline_*_run_*.png"):
        if stale_output not in timeline_expected:
            stale_output.unlink()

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
