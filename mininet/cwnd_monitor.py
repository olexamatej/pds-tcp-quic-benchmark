#!/usr/bin/env python3
"""Monitor TCP socket telemetry (including CWND) from `ss` output."""

from __future__ import annotations

import csv
import time
from threading import Thread


class CWNDMonitor:
    """Collect CWND snapshots for one destination IP."""

    def __init__(self, host, dst_ip: str = "10.0.2.2") -> None:
        self.host = host
        self.dst_ip = dst_ip
        self.data = []
        self.running = False
        self.thread = None

    def start(self, interval: float = 0.1) -> None:
        self.running = True
        self.thread = Thread(target=self._monitor, args=(interval,), daemon=True)
        self.thread.start()

    def _monitor(self, interval: float) -> None:
        while self.running:
            output = self.host.cmd(f"ss -tinm dst {self.dst_ip}")
            self._parse(output)
            time.sleep(interval)

    def _parse(self, output: str) -> None:
        for line in output.splitlines():
            if "cwnd" not in line:
                continue

            values = {"timestamp": time.time()}
            for item in line.split():
                if ":" not in item:
                    continue
                key, value = item.split(":", 1)
                try:
                    values[key] = int(value)
                except ValueError:
                    try:
                        values[key] = float(value)
                    except ValueError:
                        values[key] = value
            self.data.append(values)

    def stop(self) -> None:
        self.running = False
        if self.thread:
            self.thread.join(timeout=2)

    def save(self, filepath) -> None:
        if not self.data:
            return

        # Preserve stable column order and include late-appearing keys.
        all_keys = []
        seen = set()
        for row in self.data:
            for key in row.keys():
                if key not in seen:
                    seen.add(key)
                    all_keys.append(key)

        with open(filepath, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=all_keys)
            writer.writeheader()
            writer.writerows(self.data)
