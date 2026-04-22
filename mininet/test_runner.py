#!/usr/bin/env python3
"""Run TCP Reno/CUBIC/BBR and QUIC tests across all scenarios."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from cwnd_monitor import CWNDMonitor
from ping_monitor import PingMonitor
from topology import TestTopology
from quic.quic_client import QUICRunner


class TestRunner:
    def __init__(
        self,
        duration: int = 600,
        cooldown: float = 5.0,
        enable_recovery_probe: bool = True,
        loss_burst_second: float = 30.0,
        loss_burst_duration: float = 0.5,
        runs: int = 1,
        scenarios: list[str] | None = None,
        algorithms: list[str] | None = None,
        ping_interval: float = 0.5,
        payload_size_mib: int = 2048,
        replace_existing_runs: bool = False,
    ) -> None:
        self.duration = duration
        self.cooldown = cooldown
        self.enable_recovery_probe = enable_recovery_probe
        self.loss_burst_second = loss_burst_second
        self.loss_burst_duration = loss_burst_duration
        self.runs = runs
        self.scenarios = (
            scenarios if scenarios is not None else ["wifi", "starlink", "bufferbloat"]
        )
        self.algorithms = (
            algorithms if algorithms is not None else ["reno", "cubic", "bbr"]
        )
        self.ping_interval = ping_interval
        self.results_dir = Path("/app/results")
        self.replace_existing_runs = replace_existing_runs
        if payload_size_mib < 1:
            raise ValueError("--payload-size-mib must be at least 1")
        self.payload_file = self.results_dir / "payload" / "transfer_payload.bin"
        self.payload_size_bytes = payload_size_mib * 1024 * 1024
        self.results_dir.mkdir(exist_ok=True)

    def _run_dir(self, scenario: str, algorithm: str, run_index: int) -> Path:
        return (
            self.results_dir
            / "raw"
            / scenario
            / algorithm
            / f"run_{run_index}"
        )

    def _clear_selected_run_dirs(self) -> None:
        """Remove existing run_* directories for the selected scenario/algorithm cells."""
        raw_root = self.results_dir / "raw"
        if not raw_root.exists():
            return

        selected_algorithms = list(dict.fromkeys([*self.algorithms, "quic"]))
        removed = []
        for scenario in self.scenarios:
            for algorithm in selected_algorithms:
                algorithm_dir = raw_root / scenario / algorithm
                if not algorithm_dir.exists():
                    continue
                for run_dir in sorted(algorithm_dir.glob("run_*")):
                    if not run_dir.is_dir():
                        continue
                    shutil.rmtree(run_dir)
                    removed.append(str(run_dir))

        if removed:
            print(
                "Removed existing run directories before rerun: "
                f"{len(removed)} entries"
            )

    def _ensure_payload_file(self) -> None:
        """Create a large sparse payload file used as the transfer source."""
        self.payload_file.parent.mkdir(parents=True, exist_ok=True)
        if (
            self.payload_file.exists()
            and self.payload_file.stat().st_size >= self.payload_size_bytes
        ):
            return

        with open(self.payload_file, "wb") as handle:
            handle.truncate(self.payload_size_bytes)

        print(
            "Prepared transfer payload: "
            f"{self.payload_file} ({self.payload_size_bytes / 1024 / 1024:.0f} MiB sparse)"
        )

    @staticmethod
    def _available_congestion_controls(host) -> str:
        return host.cmd("sysctl -n net.ipv4.tcp_available_congestion_control").strip()

    @classmethod
    def _ensure_congestion_control_available(cls, host, algorithm: str) -> str:
        available_cc = cls._available_congestion_controls(host)
        if algorithm in available_cc.split():
            return available_cc

        if algorithm == "bbr":
            host.cmd("modprobe tcp_bbr >/tmp/pds_modprobe_tcp_bbr.log 2>&1 || true")
            host.cmd("sysctl -w net.core.default_qdisc=fq >/dev/null 2>&1 || true")
            available_cc = cls._available_congestion_controls(host)

        return available_cc

    @staticmethod
    def _configure_sender_qdisc(host, algorithm: str) -> str:
        if algorithm == "bbr":
            host.cmd("tc qdisc replace dev client-eth root fq >/tmp/pds_tc_client_eth.log 2>&1 || true")
        else:
            # Returning the veth to its default root qdisc keeps Reno / CUBIC runs
            # comparable with earlier measurements.
            host.cmd("tc qdisc del dev client-eth root >/tmp/pds_tc_client_eth.log 2>&1 || true")
        return host.cmd("tc qdisc show dev client-eth").strip()

    @staticmethod
    def _extract_interval_samples(iperf_json: dict) -> list[dict[str, float]]:
        samples = []
        for interval in iperf_json.get("intervals", []):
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

            samples.append(
                {
                    "end": float(end_time),
                    "mbps": float(bits_per_second) / 1_000_000.0,
                }
            )
        return samples

    @staticmethod
    def _compute_recovery_time(
        samples: list[dict[str, float]],
        loss_start: float,
        loss_duration: float,
    ) -> float | None:
        if not samples:
            return None

        pre_window = [
            item["mbps"]
            for item in samples
            if (loss_start - 5.0) <= item["end"] <= loss_start
        ]
        if not pre_window:
            return None

        baseline_mbps = sum(pre_window) / len(pre_window)
        target_mbps = baseline_mbps * 0.9
        recovery_search_start = loss_start + loss_duration

        for item in samples:
            if item["end"] < recovery_search_start:
                continue
            if item["mbps"] >= target_mbps:
                return round(item["end"] - recovery_search_start, 3)
        return None

    def run_tcp_test(
        self,
        client,
        server,
        router,
        topology: TestTopology,
        algorithm: str,
        scenario: str,
        run_index: int,
    ):
        """Run one TCP algorithm on one scenario and persist JSON/pcap/CWND."""
        run_dir = self._run_dir(scenario, algorithm, run_index)
        run_dir.mkdir(parents=True, exist_ok=True)
        pcap_file = run_dir / "capture.pcap"
        result_file = run_dir / "result.json"
        cwnd_file = run_dir / "cwnd.csv"
        ping_file = run_dir / "ping.csv"
        metadata_file = run_dir / "metadata.json"

        available_cc = self._ensure_congestion_control_available(client, algorithm)
        if algorithm not in available_cc.split():
            payload = {
                "status": "skipped",
                "scenario": scenario,
                "algorithm": algorithm,
                "reason": f"TCP congestion control {algorithm} is not available",
                "tcp_available_congestion_control": available_cc,
            }
            with open(result_file, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=2)
            self._write_metadata(
                metadata_file,
                client=client,
                router=router,
                topology=topology,
                scenario=scenario,
                algorithm=algorithm,
                run_index=run_index,
                extra={"status": "skipped", "available_cc": available_cc},
            )
            return payload

        self._configure_sender_qdisc(client, algorithm)
        client.cmd(f"sysctl -w net.ipv4.tcp_congestion_control={algorithm}")
        server.cmd("pkill iperf3; iperf3 -s -p 5201 -D")
        time.sleep(1)

        router.cmd("pkill tcpdump")
        router.cmd(
            f"tcpdump -i any -w {pcap_file} tcp port 5201 "
            f">/tmp/tcpdump_{algorithm}.log 2>&1 &"
        )

        monitor = CWNDMonitor(client)
        monitor.start(interval=0.1)
        ping = PingMonitor(client, interval=self.ping_interval)
        ping.start()

        print(f"Running {algorithm} on {scenario}, run {run_index}...")
        proc = client.popen(
            [
                "iperf3",
                "-c",
                "10.0.2.2",
                "-p",
                "5201",
                "-t",
                str(self.duration),
                "-i",
                "0.5",
                "--file",
                str(self.payload_file),
                "--json",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        loss_probe_applied = False
        if self.enable_recovery_probe and self.duration > (
            self.loss_burst_second + self.loss_burst_duration + 1
        ):
            deadline = time.time() + self.loss_burst_second
            while time.time() < deadline and proc.poll() is None:
                time.sleep(0.1)
            if proc.poll() is None:
                topology.inject_loss_burst(
                    router,
                    scenario,
                    loss_duration=self.loss_burst_duration,
                )
                loss_probe_applied = True

        stdout, stderr = proc.communicate()

        monitor.stop()
        ping_samples = ping.save(ping_file)
        router.cmd("pkill tcpdump")
        server.cmd("pkill iperf3")

        try:
            data = json.loads(stdout)
        except json.JSONDecodeError:
            print(
                f"Failed to parse iperf3 JSON for {algorithm} in "
                f"{scenario}, run {run_index}"
            )
            error_payload = {
                "status": "error",
                "scenario": scenario,
                "algorithm": algorithm,
                "run_index": run_index,
                "stderr": stderr,
                "stdout": stdout,
            }
            with open(result_file, "w", encoding="utf-8") as handle:
                json.dump(error_payload, handle, indent=2)
            monitor.save(cwnd_file)
            self._write_metadata(
                metadata_file,
                client=client,
                router=router,
                topology=topology,
                scenario=scenario,
                algorithm=algorithm,
                run_index=run_index,
                extra={"status": "error", "available_cc": available_cc},
            )
            return None

        interval_samples = self._extract_interval_samples(data)
        pds_metrics = {
            "status": "ok",
            "scenario": scenario,
            "algorithm": algorithm,
            "run_index": run_index,
            "loss_probe_applied": loss_probe_applied,
            "loss_probe_second": self.loss_burst_second if loss_probe_applied else None,
            "loss_probe_duration_s": self.loss_burst_duration
            if loss_probe_applied
            else None,
            "recovery_time_s": None,
            "interval_count": len(interval_samples),
            "ping_sample_count": len(ping_samples),
        }
        if loss_probe_applied:
            pds_metrics["recovery_time_s"] = self._compute_recovery_time(
                interval_samples,
                loss_start=self.loss_burst_second,
                loss_duration=self.loss_burst_duration,
            )

        data["pds_metrics"] = pds_metrics

        with open(result_file, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)

        monitor.save(cwnd_file)
        self._write_metadata(
            metadata_file,
            client=client,
            router=router,
            topology=topology,
            scenario=scenario,
            algorithm=algorithm,
            run_index=run_index,
            extra={
                "status": "ok",
                "available_cc": available_cc,
                "active_cc": client.cmd(
                    "sysctl -n net.ipv4.tcp_congestion_control"
                ).strip(),
            },
        )
        return data

    def _write_metadata(
        self,
        path: Path,
        client,
        router,
        topology: TestTopology,
        scenario: str,
        algorithm: str,
        run_index: int,
        extra: dict | None = None,
    ) -> None:
        payload = {
            "created_at": datetime.now(timezone.utc).isoformat(),
            "scenario": scenario,
            "algorithm": algorithm,
            "run_index": run_index,
            "duration_s": self.duration,
            "qdisc_profile": topology.scenarios.get(scenario),
            "kernel": client.cmd("uname -a").strip(),
            "router_qdisc": router.cmd("tc -s qdisc show").strip(),
            "client_qdisc": client.cmd("tc qdisc show dev client-eth").strip(),
            "loss_probe_enabled": self.enable_recovery_probe,
            "loss_burst_second": self.loss_burst_second,
            "loss_burst_duration_s": self.loss_burst_duration,
            "ping_interval_s": self.ping_interval,
            "payload_file": str(self.payload_file),
            "payload_size_bytes": self.payload_size_bytes,
        }
        if extra:
            payload.update(extra)

        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)

    def run_all(self) -> None:
        """Run all scenarios for TCP Reno/CUBIC/BBR and QUIC."""
        topology = TestTopology()
        quic = QUICRunner()
        if self.replace_existing_runs:
            self._clear_selected_run_dirs()
        self._ensure_payload_file()

        try:
            client, server, router = topology.create()

            for scenario in self.scenarios:
                print(f"\n{'=' * 60}")
                print(f"Scenario: {scenario}")
                print(f"{'=' * 60}")

                topology.apply_scenario(router, scenario)

                for run_index in range(1, self.runs + 1):
                    for algorithm in self.algorithms:
                        self.run_tcp_test(
                            client,
                            server,
                            router,
                            topology,
                            algorithm,
                            scenario,
                            run_index,
                        )
                        time.sleep(self.cooldown)

                    quic_run_dir = self._run_dir(scenario, "quic", run_index)
                    ping = PingMonitor(client, interval=self.ping_interval)
                    ping.start()
                    quic_payload = quic.run_test(
                        client,
                        server,
                        router,
                        scenario=scenario,
                        duration=self.duration,
                        run_dir=quic_run_dir,
                        topology=topology,
                        enable_recovery_probe=self.enable_recovery_probe,
                        loss_burst_second=self.loss_burst_second,
                        loss_burst_duration=self.loss_burst_duration,
                        payload_file=self.payload_file,
                    )
                    ping_samples = ping.save(quic_run_dir / "ping.csv")
                    quic_status = (
                        quic_payload.get("status")
                        if isinstance(quic_payload, dict)
                        else "unknown"
                    )
                    quic_implementation = (
                        quic_payload.get("implementation")
                        if isinstance(quic_payload, dict)
                        else None
                    )
                    self._write_metadata(
                        quic_run_dir / "metadata.json",
                        client=client,
                        router=router,
                        topology=topology,
                        scenario=scenario,
                        algorithm="quic",
                        run_index=run_index,
                        extra={
                            "status": quic_status,
                            "implementation": quic_implementation,
                            "ping_sample_count": len(ping_samples),
                            "quic_cc_mode": (
                                "aioquic default unless external binary "
                                "documents another mode"
                            ),
                            "quic_sender_state_csv": str(
                                quic_run_dir / "quic_sender_state.csv"
                            ),
                            "payload_file": str(self.payload_file),
                            "payload_size_bytes": self.payload_size_bytes,
                        },
                    )
                    time.sleep(self.cooldown)
        finally:
            topology.stop()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run PDS transport protocol experiments"
    )
    parser.add_argument(
        "--duration", type=int, default=600, help="Flow duration in seconds"
    )
    parser.add_argument(
        "--cooldown", type=float, default=5.0, help="Sleep between runs"
    )
    parser.add_argument(
        "--disable-recovery-probe",
        action="store_true",
        help="Disable short loss-burst injection and recovery metric",
    )
    parser.add_argument("--loss-burst-second", type=float, default=30.0)
    parser.add_argument("--loss-burst-duration", type=float, default=0.5)
    parser.add_argument("--runs", type=int, default=1, help="Runs per cell")
    parser.add_argument(
        "--scenarios",
        default="wifi,starlink,bufferbloat",
        help="Comma-separated scenario list",
    )
    parser.add_argument(
        "--algorithms",
        default="reno,cubic,bbr",
        help="Comma-separated TCP algorithm list",
    )
    parser.add_argument(
        "--ping-interval",
        type=float,
        default=0.5,
        help="Seconds between latency-under-load ping samples",
    )
    parser.add_argument(
        "--payload-size-mib",
        type=int,
        default=2048,
        help=(
            "Sparse payload file size used as transfer source. Keep it larger "
            "than expected transferred bytes for final duration-based runs."
        ),
    )
    parser.add_argument(
        "--replace-existing-runs",
        action="store_true",
        help=(
            "Delete existing run_* directories for the selected scenario and "
            "algorithm cells before executing the new run set."
        ),
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    runner = TestRunner(
        duration=args.duration,
        cooldown=args.cooldown,
        enable_recovery_probe=not args.disable_recovery_probe,
        loss_burst_second=args.loss_burst_second,
        loss_burst_duration=args.loss_burst_duration,
        runs=args.runs,
        scenarios=[item.strip() for item in args.scenarios.split(",") if item.strip()],
        algorithms=[item.strip() for item in args.algorithms.split(",") if item.strip()],
        ping_interval=args.ping_interval,
        payload_size_mib=args.payload_size_mib,
        replace_existing_runs=args.replace_existing_runs,
    )
    runner.run_all()
