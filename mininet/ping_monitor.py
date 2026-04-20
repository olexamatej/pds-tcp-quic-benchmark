#!/usr/bin/env python3
"""Collect latency-under-load samples with ping."""

from __future__ import annotations

import csv
import re
import signal
import subprocess
import time
from pathlib import Path


PING_RE = re.compile(
    r"(?:\[(?P<epoch>[0-9.]+)\]\s+)?(?P<bytes>\d+) bytes from "
    r"(?P<src>[0-9.]+).*icmp_seq=(?P<seq>\d+).*time=(?P<rtt>[0-9.]+) ms"
)


class PingMonitor:
    """Run ping in a Mininet host and save parsed RTT samples."""

    def __init__(self, host, dst_ip: str = "10.0.2.2", interval: float = 0.5) -> None:
        self.host = host
        self.dst_ip = dst_ip
        self.interval = interval
        self.started_at = 0.0
        self.proc = None
        self.stdout = ""
        self.stderr = ""

    def start(self) -> None:
        self.started_at = time.time()
        self.proc = self.host.popen(
            ["ping", "-D", "-i", str(self.interval), self.dst_ip],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

    def stop(self) -> list[dict[str, float | int | str]]:
        if not self.proc:
            return []

        if self.proc.poll() is None:
            self.proc.send_signal(signal.SIGINT)

        try:
            stdout, stderr = self.proc.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.terminate()
            stdout, stderr = self.proc.communicate(timeout=5)

        self.stdout = stdout
        self.stderr = stderr
        return self._parse(stdout)

    def _parse(self, output: str) -> list[dict[str, float | int | str]]:
        samples: list[dict[str, float | int | str]] = []
        fallback_index = 0

        for line in output.splitlines():
            match = PING_RE.search(line)
            if not match:
                continue

            epoch_text = match.group("epoch")
            timestamp = float(epoch_text) if epoch_text else self.started_at
            if not epoch_text:
                timestamp += fallback_index * self.interval
                fallback_index += 1

            samples.append(
                {
                    "timestamp": timestamp,
                    "relative_time_s": round(timestamp - self.started_at, 6),
                    "seq": int(match.group("seq")),
                    "src": match.group("src"),
                    "rtt_ms": float(match.group("rtt")),
                }
            )

        return samples

    def save(self, filepath: Path) -> list[dict[str, float | int | str]]:
        samples = self.stop()
        if not samples:
            return samples

        filepath.parent.mkdir(parents=True, exist_ok=True)
        with open(filepath, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(samples[0].keys()))
            writer.writeheader()
            writer.writerows(samples)

        return samples
