#!/usr/bin/env python3
"""Run QUIC tests in Mininet namespaces using aioquic."""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path


class QUICRunner:
    def __init__(self, port: int = 4433) -> None:
        self.port = port

    @staticmethod
    def _extract_interval_samples(payload: dict) -> list[dict[str, float]]:
        samples = []
        for interval in payload.get("intervals", []):
            end_time = interval.get("end")
            bits_per_second = interval.get("bits_per_second")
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
        pre_window = [
            item["mbps"]
            for item in samples
            if (loss_start - 5.0) <= item["end"] <= loss_start
        ]
        if not pre_window:
            return None

        target_mbps = (sum(pre_window) / len(pre_window)) * 0.9
        recovery_search_start = loss_start + loss_duration
        for item in samples:
            if item["end"] >= recovery_search_start and item["mbps"] >= target_mbps:
                return round(item["end"] - recovery_search_start, 3)
        return None

    def run_test(
        self,
        client,
        server,
        router,
        scenario: str = "wifi",
        duration: int = 600,
        run_dir: Path | None = None,
        topology=None,
        enable_recovery_probe: bool = True,
        loss_burst_second: float = 30.0,
        loss_burst_duration: float = 0.5,
        payload_file: Path | None = None,
    ):
        """Run QUIC flow using aioquic endpoint processes inside Mininet hosts."""
        if run_dir is None:
            run_dir = Path("/app/results/raw") / scenario / "quic" / "run_1"
        run_dir.mkdir(parents=True, exist_ok=True)

        pcap_file = run_dir / "capture.pcap"
        result_file = run_dir / "result.json"
        client_result_file = run_dir / "client_result.json"
        sender_state_file = run_dir / "quic_sender_state.csv"
        tmp_client_debug_log = "/tmp/pds_quic_debug.log"

        for path in (result_file, client_result_file, sender_state_file):
            path.unlink(missing_ok=True)

        client.cmd(f"rm -f {tmp_client_debug_log}")
        server.cmd("pkill -f aioquic_server.py || true")
        server.cmd(
            "python3 /app/quic/aioquic_server.py "
            f"--host 10.67.2.2 --port {self.port} "
            f"--duration {duration + 15} "
            ">/tmp/pds_aioquic_server.log 2>&1 &"
        )
        time.sleep(1)

        router.cmd("pkill tcpdump")
        router.cmd(
            f"tcpdump -i any -w {pcap_file} udp port {self.port} "
            ">/tmp/tcpdump_quic.log 2>&1 &"
        )

        client_command = [
            "python3",
            "/app/quic/aioquic_client.py",
            "--host",
            "10.67.2.2",
            "--port",
            str(self.port),
            "--duration",
            str(duration),
            "--interval",
            "0.5",
            "--out",
            str(client_result_file),
            "--state-out",
            str(sender_state_file),
            "--debug-log",
            tmp_client_debug_log,
        ]
        if payload_file is not None:
            client_command.extend(["--payload-file", str(payload_file)])

        proc = client.popen(
            client_command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        loss_probe_applied = False
        if (
            topology is not None
            and enable_recovery_probe
            and duration > (loss_burst_second + loss_burst_duration + 1)
        ):
            deadline = time.time() + loss_burst_second
            while time.time() < deadline and proc.poll() is None:
                time.sleep(0.1)
            if proc.poll() is None:
                topology.inject_loss_burst(
                    router,
                    scenario,
                    loss_duration=loss_burst_duration,
                )
                loss_probe_applied = True

        stdout, stderr = proc.communicate()
        return_code = proc.returncode

        router.cmd("pkill tcpdump")
        server.cmd("pkill -TERM -f aioquic_server.py || true")
        time.sleep(1)

        payload = None
        if client_result_file.exists():
            try:
                with open(client_result_file, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
            except (json.JSONDecodeError, OSError):
                payload = None

        if payload is None:
            payload = {
                "status": "error",
                "scenario": scenario,
                "implementation": "aioquic",
                "return_code": return_code,
                "stdout": stdout,
                "stderr": stderr,
                "note": "aioquic client did not emit valid JSON.",
            }

        interval_samples = self._extract_interval_samples(payload)
        payload["scenario"] = scenario
        payload["implementation"] = "aioquic"
        payload["return_code"] = return_code
        payload["client_result_file"] = str(client_result_file)
        payload["quic_sender_state_file"] = str(sender_state_file)
        payload["pds_metrics"] = {
            "loss_probe_applied": loss_probe_applied,
            "loss_probe_second": loss_burst_second if loss_probe_applied else None,
            "loss_probe_duration_s": loss_burst_duration if loss_probe_applied else None,
            "recovery_time_s": self._compute_recovery_time(
                interval_samples,
                loss_start=loss_burst_second,
                loss_duration=loss_burst_duration,
            )
            if loss_probe_applied
            else None,
            "interval_count": len(interval_samples),
        }

        with open(result_file, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)

        return payload
