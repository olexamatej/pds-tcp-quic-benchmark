#!/usr/bin/env python3
"""Generate CWND plots for TCP algorithms."""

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
    from analysis.results_loader import iter_runs
except ImportError:
    from results_loader import iter_runs  # type: ignore[no-redef]


COLORS = {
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

CWND_BIN_SECONDS = 0.5


def _save_figure(fig: plt.Figure, output_path: Path) -> Path:
    output_root = output_path.parent
    output_root.mkdir(parents=True, exist_ok=True)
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


def _label(algorithm: str, run_id: str) -> str:
    label = algorithm.upper()
    if run_id != "legacy":
        label = f"{label} {run_id}"
    return label


def _run_color(index: int) -> str:
    return RUN_COLORS[index % len(RUN_COLORS)]


def _run_sort_key(run_id: str) -> tuple[int, int | str]:
    try:
        return (0, int(run_id.rsplit("_", 1)[-1]))
    except ValueError:
        return (1, run_id)


def _load_cwnd_runs(
    scenario: str,
    input_root: Path,
    algorithms: tuple[str, ...],
    include_legacy: bool,
) -> list[tuple[str, str, pd.Series, pd.Series]]:
    loaded = []
    runs = [
        run
        for run in iter_runs(input_root, include_legacy=include_legacy)
        if run.scenario == scenario and run.algorithm in algorithms and run.cwnd_csv
    ]

    for run in runs:
        csv_path = run.cwnd_csv
        if csv_path is None or not csv_path.exists():
            continue

        data = pd.read_csv(csv_path)
        if data.empty or "timestamp" not in data.columns or "cwnd" not in data.columns:
            continue

        timestamps = pd.to_numeric(data["timestamp"], errors="coerce")
        cwnd = pd.to_numeric(data["cwnd"], errors="coerce")
        valid = timestamps.notna() & cwnd.notna()
        if not valid.any():
            continue

        timestamps = timestamps[valid]
        cwnd = cwnd[valid]
        relative_time = timestamps - timestamps.iloc[0]
        loaded.append((run.algorithm, run.run_id, relative_time, cwnd))

    return loaded


def _algorithms_with_data(
    loaded: list[tuple[str, str, pd.Series, pd.Series]],
    algorithms: tuple[str, ...],
) -> list[str]:
    present = {algorithm for algorithm, _, _, _ in loaded}
    return [algorithm for algorithm in algorithms if algorithm in present]


def _resample_cwnd(relative_time: pd.Series, cwnd: pd.Series) -> pd.DataFrame:
    """Collapse multiple socket samples into one readable active-flow series."""
    data = pd.DataFrame({"time_s": relative_time, "cwnd": cwnd}).dropna()
    if data.empty:
        return data

    data = data[data["time_s"] >= 0].copy()
    data["time_bin"] = (data["time_s"] / CWND_BIN_SECONDS).round().astype(int)
    return (
        data.groupby("time_bin", as_index=False)
        .agg(time_s=("time_s", "median"), cwnd=("cwnd", "max"))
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


def plot_cwnd_comparison(
    scenario: str,
    input_root: Path,
    output_root: Path,
    algorithms: tuple[str, ...] = ("reno", "cubic", "bbr"),
    output_suffix: str = "",
    title_suffix: str = "",
    yscale: str = "linear",
    include_legacy: bool = False,
) -> Path | None:
    """Create one CWND plot for a scenario."""
    output_path = output_root / f"cwnd_{scenario}{output_suffix}.png"
    loaded = _load_cwnd_runs(
        scenario, input_root, algorithms, include_legacy=include_legacy
    )
    if not loaded:
        _remove_stale_plot(output_path)
        return None

    panel_algorithms = _algorithms_with_data(loaded, algorithms)
    fig, axes = plt.subplots(
        len(panel_algorithms),
        1,
        figsize=(12, 3.6 * len(panel_algorithms)),
        sharex=True,
        squeeze=False,
    )
    for axis, algorithm in zip(axes.ravel(), panel_algorithms):
        panel_values: list[float] = []
        algorithm_runs = [
            item for item in loaded if item[0] == algorithm
        ]
        for index, (_, run_id, relative_time, cwnd) in enumerate(algorithm_runs):
            series = _resample_cwnd(relative_time, cwnd)
            if series.empty:
                continue
            panel_values.extend(series["cwnd"].tolist())
            axis.plot(
                series["time_s"],
                series["cwnd"],
                label=_label(algorithm, run_id),
                color=_run_color(index),
                linewidth=1.6,
                alpha=0.85,
            )

        axis.set_ylabel(f"{algorithm.upper()}\nCWND")
        axis.grid(True, alpha=0.3)
        axis.margins(y=0.12)
        if yscale == "log":
            axis.set_yscale("symlog", linthresh=1)
            axis.grid(True, which="minor", alpha=0.15)
        else:
            _apply_readable_ylim(axis, panel_values)
        axis.legend(
            loc="upper left",
            bbox_to_anchor=(1.01, 1.0),
            borderaxespad=0.0,
            fontsize="small",
        )

    axes.ravel()[-1].set_xlabel("Time (seconds)")
    fig.suptitle(
        f"CWND Evolution - {scenario}{title_suffix} "
        f"(independent y-axes, {CWND_BIN_SECONDS:g}s active-flow bins)",
        y=0.995,
    )

    return _save_figure(fig, output_path)


def plot_cwnd_run_comparison(
    scenario: str,
    run_id: str,
    input_root: Path,
    output_root: Path,
    algorithms: tuple[str, ...] = ("reno", "cubic", "bbr"),
    include_legacy: bool = False,
) -> Path | None:
    """Create a low-noise CWND plot for one scenario/run pair."""
    output_path = output_root / f"cwnd_{scenario}_{run_id}.png"
    loaded = [
        item
        for item in _load_cwnd_runs(
            scenario, input_root, algorithms, include_legacy=include_legacy
        )
        if item[1] == run_id
    ]
    if not loaded:
        _remove_stale_plot(output_path)
        return None

    panel_algorithms = _algorithms_with_data(loaded, algorithms)
    fig, axes = plt.subplots(
        len(panel_algorithms),
        1,
        figsize=(12, 3.6 * len(panel_algorithms)),
        sharex=True,
        squeeze=False,
    )

    for axis, algorithm in zip(axes.ravel(), panel_algorithms):
        panel_values: list[float] = []
        algorithm_runs = [item for item in loaded if item[0] == algorithm]
        for _, _, relative_time, cwnd in algorithm_runs:
            series = _resample_cwnd(relative_time, cwnd)
            if series.empty:
                continue
            panel_values.extend(series["cwnd"].tolist())
            axis.plot(
                series["time_s"],
                series["cwnd"],
                label=algorithm.upper(),
                color=COLORS.get(algorithm, "#6b7280"),
                linewidth=1.8,
                alpha=0.9,
            )

        axis.set_ylabel(f"{algorithm.upper()}\nCWND")
        axis.grid(True, alpha=0.3)
        axis.margins(y=0.12)
        _apply_readable_ylim(axis, panel_values)
        axis.legend(
            loc="upper left",
            bbox_to_anchor=(1.01, 1.0),
            borderaxespad=0.0,
            fontsize="small",
        )

    axes.ravel()[-1].set_xlabel("Time (seconds)")
    fig.suptitle(
        f"CWND Evolution - {scenario} - {run_id} "
        f"(one run, independent y-axes, {CWND_BIN_SECONDS:g}s active-flow bins)",
        y=0.995,
    )

    return _save_figure(fig, output_path)


def plot_cwnd_by_algorithm(
    scenario: str,
    input_root: Path,
    output_root: Path,
    algorithm: str,
    include_legacy: bool = False,
) -> Path | None:
    """Create a CWND plot for one algorithm in one scenario."""
    output_path = output_root / f"cwnd_{scenario}_{algorithm}.png"
    loaded = _load_cwnd_runs(
        scenario, input_root, (algorithm,), include_legacy=include_legacy
    )
    if not loaded:
        _remove_stale_plot(output_path)
        return None

    fig, axis = plt.subplots(figsize=(12, 5))
    panel_values: list[float] = []
    for index, (_, run_id, relative_time, cwnd) in enumerate(loaded):
        series = _resample_cwnd(relative_time, cwnd)
        if series.empty:
            continue
        panel_values.extend(series["cwnd"].tolist())
        axis.plot(
            series["time_s"],
            series["cwnd"],
            label=_label(algorithm, run_id),
            color=_run_color(index),
            linewidth=1.6,
            alpha=0.85,
        )

    axis.set_xlabel("Time (seconds)")
    axis.set_ylabel("CWND (packets)")
    axis.set_title(
        f"CWND Evolution - {scenario} - {algorithm.upper()} "
        f"({CWND_BIN_SECONDS:g}s active-flow bins)"
    )
    axis.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0), borderaxespad=0.0)
    axis.grid(True, alpha=0.3)
    _apply_readable_ylim(axis, panel_values)

    return _save_figure(fig, output_path)


def plot_all(
    input_root: Path,
    output_root: Path,
    include_legacy: bool = False,
) -> list[Path]:
    """Plot all scenarios found under input_root."""
    outputs: list[Path] = []
    if not input_root.exists():
        return outputs

    scenarios = sorted(
        {run.scenario for run in iter_runs(input_root, include_legacy=include_legacy)}
    )
    for scenario in scenarios:
        scenario_run_ids = sorted(
            {
                run.run_id
                for run in iter_runs(input_root, include_legacy=include_legacy)
                if run.scenario == scenario and run.cwnd_csv
            },
            key=_run_sort_key,
        )
        requested_plots = [
            plot_cwnd_comparison(
                scenario=scenario,
                input_root=input_root,
                output_root=output_root,
                include_legacy=include_legacy,
            ),
            plot_cwnd_comparison(
                scenario=scenario,
                input_root=input_root,
                output_root=output_root,
                output_suffix="_log",
                title_suffix=" (log scale)",
                yscale="log",
                include_legacy=include_legacy,
            ),
            plot_cwnd_comparison(
                scenario=scenario,
                input_root=input_root,
                output_root=output_root,
                algorithms=("reno", "cubic"),
                output_suffix="_reno_cubic",
                title_suffix=" - Reno vs CUBIC",
                include_legacy=include_legacy,
            ),
        ]
        requested_plots.extend(
            plot_cwnd_by_algorithm(
                scenario=scenario,
                input_root=input_root,
                output_root=output_root,
                algorithm=algorithm,
                include_legacy=include_legacy,
            )
            for algorithm in ("reno", "cubic", "bbr")
        )
        requested_plots.extend(
            plot_cwnd_run_comparison(
                scenario=scenario,
                run_id=run_id,
                input_root=input_root,
                output_root=output_root,
                include_legacy=include_legacy,
            )
            for run_id in scenario_run_ids
        )
        outputs.extend(output for output in requested_plots if output is not None)
    return outputs


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate CWND comparison charts")
    parser.add_argument(
        "--input-root", default="results/raw", help="Raw results directory"
    )
    parser.add_argument(
        "--output-root", default="results/plots", help="Output plot directory"
    )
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
        print("No CWND plots generated (missing *_cwnd.csv files).")
    else:
        for path in generated:
            print(f"Generated: {path}")
