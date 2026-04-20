#!/usr/bin/env python3
"""Small aioquic throughput client used by the PDS Mininet runner."""

from __future__ import annotations

import argparse
import asyncio
import json
import ssl
import time
from pathlib import Path

from aioquic.asyncio import connect
from aioquic.asyncio.protocol import QuicConnectionProtocol
from aioquic.quic.configuration import QuicConfiguration
from aioquic.quic.events import HandshakeCompleted, StreamDataReceived


class ThroughputClientProtocol(QuicConnectionProtocol):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.handshake_at: float | None = None
        self.response_received = asyncio.Event()

    def quic_event_received(self, event) -> None:
        if isinstance(event, HandshakeCompleted):
            self.handshake_at = time.monotonic()
        elif isinstance(event, StreamDataReceived) and event.end_stream:
            self.response_received.set()

    async def send_for_duration(
        self,
        duration: float,
        interval: float,
        chunk_size: int,
    ) -> dict:
        stream_id = self._quic.get_next_available_stream_id(is_unidirectional=False)
        payload = b"x" * chunk_size
        started_at_wall = time.time()
        started_at = time.monotonic()
        deadline = started_at + duration
        next_interval = started_at + interval
        total_bytes = 0
        interval_bytes = 0
        intervals = []
        blocked_count = 0
        send_count = 0

        while time.monotonic() < deadline:
            try:
                self._quic.send_stream_data(stream_id, payload, end_stream=False)
                total_bytes += len(payload)
                interval_bytes += len(payload)
                send_count += 1
                self.transmit()
            except BufferError:
                blocked_count += 1
                await asyncio.sleep(0.002)
                continue

            now = time.monotonic()
            if now >= next_interval:
                elapsed_interval = max(now - (next_interval - interval), 0.001)
                intervals.append(
                    {
                        "start": round(next_interval - interval - started_at, 6),
                        "end": round(now - started_at, 6),
                        "seconds": round(elapsed_interval, 6),
                        "bytes": interval_bytes,
                        "bits_per_second": (interval_bytes * 8.0) / elapsed_interval,
                    }
                )
                interval_bytes = 0
                next_interval = now + interval

            if send_count % 32 == 0:
                await asyncio.sleep(0)

        self._quic.send_stream_data(stream_id, b"", end_stream=True)
        self.transmit()

        try:
            await asyncio.wait_for(self.response_received.wait(), timeout=5)
        except asyncio.TimeoutError:
            pass

        finished_at = time.monotonic()
        if interval_bytes:
            intervals.append(
                {
                    "start": round(max(next_interval - interval - started_at, 0.0), 6),
                    "end": round(finished_at - started_at, 6),
                    "seconds": round(max(finished_at - (next_interval - interval), 0.001), 6),
                    "bytes": interval_bytes,
                    "bits_per_second": (interval_bytes * 8.0)
                    / max(finished_at - (next_interval - interval), 0.001),
                }
            )

        active_duration = max(finished_at - started_at, 0.001)
        return {
            "status": "ok",
            "implementation": "aioquic",
            "role": "client",
            "started_at_unix": started_at_wall,
            "duration_s": active_duration,
            "handshake_time_s": (
                round(self.handshake_at - started_at, 6)
                if self.handshake_at is not None
                else None
            ),
            "bytes_sent": total_bytes,
            "blocked_count": blocked_count,
            "throughput_mbps": (total_bytes * 8.0) / active_duration / 1_000_000.0,
            "intervals": intervals,
        }


def build_config() -> QuicConfiguration:
    configuration = QuicConfiguration(is_client=True, alpn_protocols=["pds-quic"])
    configuration.verify_mode = ssl.CERT_NONE
    configuration.max_data = 64 * 1024 * 1024
    configuration.max_stream_data = 64 * 1024 * 1024
    return configuration


async def run_client(args: argparse.Namespace) -> dict:
    configuration = build_config()
    async with connect(
        args.host,
        args.port,
        configuration=configuration,
        create_protocol=ThroughputClientProtocol,
        wait_connected=True,
    ) as protocol:
        assert isinstance(protocol, ThroughputClientProtocol)
        return await protocol.send_for_duration(
            duration=args.duration,
            interval=args.interval,
            chunk_size=args.chunk_size,
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run aioquic throughput client")
    parser.add_argument("--host", default="10.0.2.2")
    parser.add_argument("--port", type=int, default=4433)
    parser.add_argument("--duration", type=float, default=60.0)
    parser.add_argument("--interval", type=float, default=0.5)
    parser.add_argument("--chunk-size", type=int, default=16384)
    parser.add_argument("--out")
    return parser.parse_args()


if __name__ == "__main__":
    arguments = parse_args()
    try:
        payload = asyncio.run(run_client(arguments))
    except Exception as exc:  # noqa: BLE001 - persisted for experiment debugging
        payload = {
            "status": "error",
            "implementation": "aioquic",
            "error": repr(exc),
        }

    if arguments.out:
        output_path = Path(arguments.out)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
    print(json.dumps(payload), flush=True)
