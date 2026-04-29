#!/usr/bin/env python3
"""Monitor TCP socket telemetry (including CWND) from `ss` output."""

from __future__ import annotations

import csv
import time
from threading import Thread


class CWNDMonitor:
    """Collect CWND snapshots for one destination IP."""

    def __init__(
        self,
        host,
        dst_ip: str = "10.67.2.2",
        min_bytes_sent: int = 1000,
    ) -> None:
        self.host = host
        self.dst_ip = dst_ip
        self.min_bytes_sent = min_bytes_sent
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
        timestamp = time.time()
        candidates = []
        for line in output.splitlines():
            if "cwnd" not in line:
                continue

            values = {"timestamp": timestamp}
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
            candidates.append(values)

        if not candidates:
            return

        meaningful = [
            row
            for row in candidates
            if self._as_float(row.get("bytes_sent")) is not None
            and self._as_float(row.get("bytes_sent")) >= self.min_bytes_sent
        ]
        selected_pool = meaningful or ([] if len(candidates) > 1 else candidates)
        if not selected_pool:
            return

        selected = max(
            selected_pool,
            key=lambda row: self._as_float(row.get("bytes_sent")) or 0.0,
        ).copy()
        selected["matched_sockets"] = len(candidates)
        selected["filtered_aux_sockets"] = len(candidates) - 1
        self.data.append(selected)

    @staticmethod
    def _as_float(value) -> float | None:
        if value is None:
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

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
