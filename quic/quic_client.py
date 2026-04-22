#!/usr/bin/env python3
"""Run QUIC tests in Mininet namespaces (same path as TCP tests)."""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path


class QUICRunner:
    def __init__(self, binary_dir: str = "/app/quic/bin", port: int = 4433) -> None:
        self.binary_dir = binary_dir
        self.port = port

    @staticmethod
    def _recommended_client_buffer_bytes(scenario: str) -> int:
        return {
            "wifi": 1 * 1024 * 1024,
            "bufferbloat": 1 * 1024 * 1024,
            "starlink": 8 * 1024 * 1024,
        }.get(scenario, 4 * 1024 * 1024)

    @staticmethod
    def _is_executable(host, path: str) -> bool:
        output = host.cmd(f"test -x {path} && echo OK || echo MISSING")
        return output.strip().endswith("OK")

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
        """Run QUIC flow using endpoint processes inside Mininet hosts."""
        if run_dir is None:
            run_dir = Path("/app/results/raw") / scenario / "quic" / "run_1"
        run_dir.mkdir(parents=True, exist_ok=True)

        pcap_file = run_dir / "capture.pcap"
        result_file = run_dir / "result.json"
        server_result_file = run_dir / "server_result.json"

        server_bin = f"{self.binary_dir}/quic-server"
        client_bin = f"{self.binary_dir}/quic-client"

        if self._is_executable(server, server_bin) and self._is_executable(client, client_bin):
            payload = self._run_external_binaries(
                client=client,
                server=server,
                router=router,
                scenario=scenario,
                duration=duration,
                pcap_file=pcap_file,
                result_file=result_file,
                server_bin=server_bin,
                client_bin=client_bin,
            )
        else:
            payload = self._run_aioquic(
                client=client,
                server=server,
                router=router,
                scenario=scenario,
                duration=duration,
                pcap_file=pcap_file,
                result_file=result_file,
                server_result_file=server_result_file,
                topology=topology,
                enable_recovery_probe=enable_recovery_probe,
                loss_burst_second=loss_burst_second,
                loss_burst_duration=loss_burst_duration,
                payload_file=payload_file,
            )

        return payload

    def _run_external_binaries(
        self,
        client,
        server,
        router,
        scenario: str,
        duration: int,
        pcap_file: Path,
        result_file: Path,
        server_bin: str,
        client_bin: str,
    ) -> dict:
        server.cmd("pkill -f quic-server || true")
        server.cmd(
            f"{server_bin} --bind 10.0.2.2:{self.port} "
            ">/tmp/quic_server.log 2>&1 &"
        )
        time.sleep(1)

        router.cmd("pkill tcpdump")
        router.cmd(
            f"tcpdump -i any -w {pcap_file} udp port {self.port} "
            ">/tmp/tcpdump_quic.log 2>&1 &"
        )

        output = client.cmd(
            f"{client_bin} --connect 10.0.2.2:{self.port} --duration {duration} --json"
        )

        router.cmd("pkill tcpdump")
        server.cmd("pkill -f quic-server || true")

        try:
            payload = json.loads(output)
        except json.JSONDecodeError:
            payload = {
                "status": "ok",
                "scenario": scenario,
                "implementation": "external",
                "raw_output": output,
                "note": "Output was not valid JSON; stored raw payload.",
            }

        payload.setdefault("status", "ok")
        payload.setdefault("scenario", scenario)
        payload.setdefault("implementation", "external")

        with open(result_file, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)

        return payload

    def _run_aioquic(
        self,
        client,
        server,
        router,
        scenario: str,
        duration: int,
        pcap_file: Path,
        result_file: Path,
        server_result_file: Path,
        topology,
        enable_recovery_probe: bool,
        loss_burst_second: float,
        loss_burst_duration: float,
        payload_file: Path | None,
    ) -> dict:
        run_dir = result_file.parent
        client_result_file = result_file.with_name("client_result.json")
        sender_state_file = result_file.with_name("quic_sender_state.csv")
        client_debug_log = run_dir / "client_debug.log"
        server_log_file = run_dir / "server.log"
        tmp_client_debug_log = "/tmp/pds_quic_debug.log"
        max_buffered_bytes = self._recommended_client_buffer_bytes(scenario)

        for path in (
            result_file,
            client_result_file,
            server_result_file,
            sender_state_file,
            client_debug_log,
            server_log_file,
        ):
            path.unlink(missing_ok=True)

        client.cmd(f"rm -f {tmp_client_debug_log}")
        server.cmd("rm -f /tmp/pds_aioquic_server.log")
        server.cmd("pkill -f aioquic_server.py || true")
        server.cmd(
            "python3 /app/quic/aioquic_server.py "
            f"--host 10.0.2.2 --port {self.port} "
            f"--duration {duration + 15} --out {server_result_file} "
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
            "10.0.2.2",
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
            "--max-buffered-bytes",
            str(max_buffered_bytes),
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
        client.cmd(
            f"test -f {tmp_client_debug_log} && cp {tmp_client_debug_log} "
            f"{client_debug_log} || true"
        )
        server.cmd(
            "test -f /tmp/pds_aioquic_server.log && cp /tmp/pds_aioquic_server.log "
            f"{server_log_file} || true"
        )

        payload = None
        if client_result_file.exists():
            try:
                with open(client_result_file, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
            except (json.JSONDecodeError, OSError):
                payload = None

        if payload is None:
            try:
                payload = json.loads(stdout.strip().splitlines()[-1])
            except json.JSONDecodeError:
                payload = {
                    "status": "error",
                    "scenario": scenario,
                    "implementation": "aioquic",
                    "return_code": return_code,
                    "stdout": stdout,
                    "stderr": stderr,
                    "note": "aioquic client did not emit valid JSON.",
                }
            except IndexError:
                payload = {
                    "status": "error",
                    "scenario": scenario,
                    "implementation": "aioquic",
                    "return_code": return_code,
                    "stdout": stdout,
                    "stderr": stderr,
                    "note": "aioquic client emitted no output.",
                }

        interval_samples = self._extract_interval_samples(payload)
        payload["scenario"] = scenario
        payload["implementation"] = "aioquic"
        payload["return_code"] = return_code
        payload["client_result_file"] = str(client_result_file)
        payload["quic_sender_state_file"] = str(sender_state_file)
        payload["client_debug_log"] = str(client_debug_log)
        payload["server_log_file"] = str(server_log_file)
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
            "client_max_buffered_bytes": max_buffered_bytes,
            "quic_cc_mode": "aioquic default (document as QUIC stack limitation)",
        }

        server_payload = None
        if server_result_file.exists():
            try:
                with open(server_result_file, "r", encoding="utf-8") as handle:
                    server_payload = json.load(handle)
            except (json.JSONDecodeError, OSError):
                server_payload = None
        if server_payload:
            payload["server_metrics"] = server_payload
            try:
                bytes_received = float(server_payload.get("bytes_received") or 0)
            except (TypeError, ValueError):
                bytes_received = 0.0
            if (
                payload.get("status") == "error"
                and server_payload.get("status") == "ok"
                and bytes_received > 0
            ):
                payload["status"] = "partial_ok"
                payload["note"] = (
                    "aioquic client did not emit a complete JSON result, but "
                    "the server measured a completed transfer window. Use "
                    "server_metrics for throughput and mark this as a fallback "
                    "QUIC measurement."
                )
                payload["throughput_mbps"] = server_payload.get("throughput_mbps")
                payload["handshake_time_s"] = server_payload.get("handshake_time_s")

        if return_code not in (None, 0):
            payload["dmesg_tail"] = client.cmd("dmesg | tail -20")

        with open(result_file, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)

        return payload
