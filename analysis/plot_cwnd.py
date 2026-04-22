#!/usr/bin/env python3
"""Generate TCP CWND and QUIC sender-state plots."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

try:
    from analysis.results_loader import iter_runs, load_json
except ImportError:
    from results_loader import iter_runs, load_json  # type: ignore[no-redef]


TCP_COLORS = {
    "reno": "#2563eb",
    "cubic": "#16a34a",
    "bbr": "#f59e0b",
}

RUN_COLORS = (
    "#2563eb",
    "#dc2626",
    "#16a34a",
    "#f59e0b",
    "#7c3aed",
    "#0891b2",
    "#db2777",
    "#65a30d",
)

QUIC_STATE_COLORS = {
    "congestion_window_datagrams": "#dc2626",
    "bytes_in_flight_datagrams": "#2563eb",
}

CWND_BIN_SECONDS = 0.5
MIN_BYTES_SENT = 1000.0
DISPLAY_XMAX = {
    "starlink": 90.0,
    "bufferbloat": 150.0,
}


def _save_figure(fig: plt.Figure, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    with NamedTemporaryFile(
        dir=output_path.parent, suffix=output_path.suffix, delete=False
    ) as tmp_file:
        tmp_path = Path(tmp_file.name)
    try:
        fig.savefig(tmp_path, dpi=300)
        tmp_path.chmod(0o644)
        tmp_path.replace(output_path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink()
    plt.close(fig)
    return output_path


def _remove_stale_plot(output_path: Path) -> None:
    if output_path.exists():
        output_path.unlink()


def _run_color(index: int) -> str:
    return RUN_COLORS[index % len(RUN_COLORS)]


def _run_sort_key(run_id: str) -> tuple[int, int | str]:
    try:
        return (0, int(run_id.rsplit("_", 1)[-1]))
    except ValueError:
        return (1, run_id)


def _prepare_tcp_cwnd_series(data: pd.DataFrame) -> pd.DataFrame:
    if data.empty or "timestamp" not in data.columns or "cwnd" not in data.columns:
        return pd.DataFrame()

    timestamps = pd.to_numeric(data["timestamp"], errors="coerce")
    cwnd = pd.to_numeric(data["cwnd"], errors="coerce")
    base_valid = timestamps.notna() & cwnd.notna()
    if not base_valid.any():
        return pd.DataFrame()

    base_time = float(timestamps[base_valid].iloc[0])
    series = pd.DataFrame(
        {
            "timestamp": timestamps[base_valid],
            "cwnd": cwnd[base_valid],
        }
    ).copy()

    if "bytes_sent" in data.columns:
        bytes_sent = pd.to_numeric(data["bytes_sent"], errors="coerce")
        series["bytes_sent"] = bytes_sent[base_valid].to_numpy()
        active = series[series["bytes_sent"].fillna(0.0) >= MIN_BYTES_SENT].copy()
        if active.empty:
            active = series[series["bytes_sent"].fillna(0.0) > 0.0].copy()
        if not active.empty:
            series = active

    if series.empty:
        return series

    series["time_s"] = series["timestamp"] - base_time
    return series[["time_s", "cwnd"]].sort_values("time_s")


def _load_tcp_cwnd_runs(
    scenario: str,
    input_root: Path,
    algorithms: tuple[str, ...],
    include_legacy: bool,
) -> list[tuple[str, str, pd.DataFrame]]:
    loaded: list[tuple[str, str, pd.DataFrame]] = []
    runs = [
        run
        for run in iter_runs(input_root, include_legacy=include_legacy)
        if run.scenario == scenario and run.algorithm in algorithms and run.cwnd_csv
    ]

    for run in runs:
        if run.cwnd_csv is None or not run.cwnd_csv.exists():
            continue
        series = _prepare_tcp_cwnd_series(pd.read_csv(run.cwnd_csv))
        if series.empty:
            continue
        loaded.append((run.algorithm, run.run_id, series))

    return loaded


def _load_quic_sender_state(
    scenario: str,
    run_id: str,
    input_root: Path,
    include_legacy: bool,
) -> pd.DataFrame:
    for run in iter_runs(input_root, include_legacy=include_legacy):
        if (
            run.scenario == scenario
            and run.algorithm == "quic"
            and run.run_id == run_id
            and run.quic_sender_state_csv
            and run.quic_sender_state_csv.exists()
        ):
            data = pd.read_csv(run.quic_sender_state_csv)
            required = {
                "relative_time_s",
                "congestion_window_datagrams",
                "bytes_in_flight_datagrams",
            }
            if required.issubset(data.columns):
                return data.sort_values("relative_time_s")
    return pd.DataFrame()


def _resample_tcp_cwnd(series: pd.DataFrame) -> pd.DataFrame:
    if series.empty:
        return series

    data = series.dropna().copy()
    data = data[data["time_s"] >= 0].sort_values("time_s")
    if data.empty:
        return data

    data["time_bin"] = (data["time_s"] // CWND_BIN_SECONDS).astype(int)
    return (
        data.groupby("time_bin", as_index=False)
        .agg(time_s=("time_s", "last"), cwnd=("cwnd", "last"))
        .sort_values("time_s")
    )


def _apply_readable_ylim(axis: plt.Axes, values: list[float]) -> None:
    if not values:
        return

    series = pd.Series(values).dropna()
    series = series[series >= 0]
    if series.empty:
        return

    maximum = float(series.max())
    high_percentile = float(series.quantile(0.98))
    if high_percentile <= 0 or maximum <= high_percentile * 1.8:
        return

    upper = high_percentile * 1.25
    axis.set_ylim(bottom=0, top=upper)
    axis.text(
        0.01,
        0.94,
        f"zoomed; max {maximum:.0f}",
        transform=axis.transAxes,
        ha="left",
        va="top",
        fontsize="small",
        color="#374151",
        bbox={"boxstyle": "round,pad=0.2", "facecolor": "white", "alpha": 0.7},
    )


def _cropped_title_suffix(display_xmax: float | None, full_duration: float | None) -> str:
    if display_xmax is None or full_duration is None:
        return ""
    if full_duration <= display_xmax + 0.5:
        return ""
    return f", first {display_xmax:g}s of {full_duration:g}s run"


def _run_duration_seconds(scenario: str, run_id: str, input_root: Path, include_legacy: bool) -> float | None:
    for run in iter_runs(input_root, include_legacy=include_legacy):
        if run.scenario != scenario or run.run_id != run_id:
            continue

        metadata = load_json(run.metadata_json)
        if metadata:
            value = metadata.get("duration_s")
            try:
                return float(value) if value is not None else None
            except (TypeError, ValueError):
                pass

        payload = load_json(run.result_json)
        if payload:
            value = payload.get("duration_s")
            try:
                return float(value) if value is not None else None
            except (TypeError, ValueError):
                return None
    return None


def plot_tcp_cwnd_run(
    scenario: str,
    run_id: str,
    input_root: Path,
    output_root: Path,
    algorithms: tuple[str, ...] = ("reno", "cubic", "bbr"),
    include_legacy: bool = False,
) -> Path | None:
    output_path = output_root / f"cwnd_{scenario}_{run_id}.png"
    loaded = [
        item
        for item in _load_tcp_cwnd_runs(
            scenario, input_root, algorithms, include_legacy=include_legacy
        )
        if item[1] == run_id
    ]
    if not loaded:
        _remove_stale_plot(output_path)
        return None

    full_duration = _run_duration_seconds(
        scenario,
        run_id,
        input_root,
        include_legacy=include_legacy,
    )
    panel_algorithms = [algorithm for algorithm in algorithms if any(item[0] == algorithm for item in loaded)]
    fig, axes = plt.subplots(
        len(panel_algorithms),
        1,
        figsize=(12, 3.5 * len(panel_algorithms)),
        sharex=True,
        squeeze=False,
    )

    for axis, algorithm in zip(axes.ravel(), panel_algorithms):
        panel_values: list[float] = []
        for _, _, series in [item for item in loaded if item[0] == algorithm]:
            resampled = _resample_tcp_cwnd(series)
            if resampled.empty:
                continue
            x_max = DISPLAY_XMAX.get(scenario)
            if x_max is not None:
                resampled = resampled[resampled["time_s"] <= x_max].copy()
            if resampled.empty:
                continue
            panel_values.extend(resampled["cwnd"].tolist())
            axis.plot(
                resampled["time_s"],
                resampled["cwnd"],
                color=TCP_COLORS.get(algorithm, "#6b7280"),
                linewidth=1.8,
                alpha=0.9,
            )

        axis.set_ylabel(f"{algorithm.upper()}\nCWND\n(segments)")
        axis.grid(True, alpha=0.3)
        axis.margins(y=0.12)
        _apply_readable_ylim(axis, panel_values)

    axes.ravel()[-1].set_xlabel("Time (seconds)")
    x_max = DISPLAY_XMAX.get(scenario)
    if x_max is not None:
        axes.ravel()[-1].set_xlim(0, x_max)
    fig.suptitle(
        f"TCP CWND Evolution - {scenario} - {run_id} "
        f"({CWND_BIN_SECONDS:g}s end-of-bin samples, segments"
        f"{_cropped_title_suffix(x_max, full_duration)})",
        y=0.995,
    )
    return _save_figure(fig, output_path)


def plot_quic_sender_state_run(
    scenario: str,
    run_id: str,
    input_root: Path,
    output_root: Path,
    include_legacy: bool = False,
) -> Path | None:
    output_path = output_root / f"quic_sender_state_{scenario}_{run_id}.png"
    data = _load_quic_sender_state(
        scenario, run_id, input_root, include_legacy=include_legacy
    )
    if data.empty:
        _remove_stale_plot(output_path)
        return None

    data = data.copy()
    data["relative_time_s"] = pd.to_numeric(data["relative_time_s"], errors="coerce")
    data["congestion_window_datagrams"] = pd.to_numeric(
        data["congestion_window_datagrams"], errors="coerce"
    )
    data["bytes_in_flight_datagrams"] = pd.to_numeric(
        data["bytes_in_flight_datagrams"], errors="coerce"
    )
    data = data.dropna(
        subset=[
            "relative_time_s",
            "congestion_window_datagrams",
            "bytes_in_flight_datagrams",
        ]
    )
    if data.empty:
        _remove_stale_plot(output_path)
        return None

    fig, axis = plt.subplots(figsize=(12, 5.5))
    markevery = max(len(data) // 18, 1)

    axis.fill_between(
        data["relative_time_s"],
        data["bytes_in_flight_datagrams"],
        data["congestion_window_datagrams"],
        where=(
            data["congestion_window_datagrams"]
            >= data["bytes_in_flight_datagrams"]
        ),
        color="#fca5a5",
        alpha=0.32,
        interpolate=True,
        label="CWND headroom",
    )
    axis.plot(
        data["relative_time_s"],
        data["bytes_in_flight_datagrams"],
        color=QUIC_STATE_COLORS["bytes_in_flight_datagrams"],
        linewidth=1.5,
        linestyle="--",
        alpha=0.8,
    )
    axis.plot(
        data["relative_time_s"],
        data["congestion_window_datagrams"],
        color=QUIC_STATE_COLORS["congestion_window_datagrams"],
        linewidth=2.2,
        label="Congestion window",
        zorder=3,
    )
    axis.plot(
        data["relative_time_s"],
        data["bytes_in_flight_datagrams"],
        color=QUIC_STATE_COLORS["bytes_in_flight_datagrams"],
        linewidth=0,
        marker="o",
        markersize=4,
        markerfacecolor="white",
        markeredgewidth=1.0,
        markeredgecolor=QUIC_STATE_COLORS["bytes_in_flight_datagrams"],
        markevery=markevery,
        label="Bytes in flight",
        zorder=4,
    )

    lower = min(
        float(data["congestion_window_datagrams"].min()),
        float(data["bytes_in_flight_datagrams"].min()),
    )
    upper = max(
        float(data["congestion_window_datagrams"].max()),
        float(data["bytes_in_flight_datagrams"].max()),
    )
    padding = max((upper - lower) * 0.08, 10.0)

    axis.set_xlabel("Time (seconds)")
    axis.set_ylabel("Datagrams")
    axis.set_ylim(max(lower - padding, 0.0), upper + padding)
    axis.grid(True, alpha=0.3)
    axis.legend(loc="upper left", ncol=3)

    fig.suptitle(
        f"QUIC Sender State - {scenario} - {run_id} (aioquic internal metrics)",
        y=0.995,
    )
    return _save_figure(fig, output_path)


def plot_all(
    input_root: Path,
    output_root: Path,
    include_legacy: bool = False,
) -> list[Path]:
    outputs: list[Path] = []
    if not input_root.exists():
        return outputs

    runs = iter_runs(input_root, include_legacy=include_legacy)
    scenarios = sorted({run.scenario for run in runs})

    for scenario in scenarios:
        tcp_run_ids = sorted(
            {
                run.run_id
                for run in runs
                if run.scenario == scenario and run.cwnd_csv
            },
            key=_run_sort_key,
        )
        quic_run_ids = sorted(
            {
                run.run_id
                for run in runs
                if run.scenario == scenario and run.quic_sender_state_csv
            },
            key=_run_sort_key,
        )

        expected_tcp = {output_root / f"cwnd_{scenario}_{run_id}.png" for run_id in tcp_run_ids}
        for stale_output in output_root.glob(f"cwnd_{scenario}_run_*.png"):
            if stale_output not in expected_tcp:
                stale_output.unlink()

        expected_quic = {
            output_root / f"quic_sender_state_{scenario}_{run_id}.png"
            for run_id in quic_run_ids
        }
        for stale_output in output_root.glob(f"quic_sender_state_{scenario}_run_*.png"):
            if stale_output not in expected_quic:
                stale_output.unlink()

        for run_id in tcp_run_ids:
            generated = plot_tcp_cwnd_run(
                scenario=scenario,
                run_id=run_id,
                input_root=input_root,
                output_root=output_root,
                include_legacy=include_legacy,
            )
            if generated is not None:
                outputs.append(generated)

        for run_id in quic_run_ids:
            generated = plot_quic_sender_state_run(
                scenario=scenario,
                run_id=run_id,
                input_root=input_root,
                output_root=output_root,
                include_legacy=include_legacy,
            )
            if generated is not None:
                outputs.append(generated)

    return outputs


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate TCP CWND and QUIC sender-state charts")
    parser.add_argument("--input-root", default="results/raw", help="Raw results directory")
    parser.add_argument("--output-root", default="results/plots", help="Output plot directory")
    parser.add_argument(
        "--include-legacy",
        action="store_true",
        help="Include old flat CWND CSV artifacts in plots",
    )
    return parser.parse_args()


if __name__ == "__main__":
    arguments = parse_args()
    generated = plot_all(
        Path(arguments.input_root),
        Path(arguments.output_root),
        include_legacy=arguments.include_legacy,
    )
    if not generated:
        print("No TCP CWND or QUIC sender-state plots generated.")
    else:
        for path in generated:
            print(f"Generated: {path}")
