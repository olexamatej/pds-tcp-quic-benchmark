#!/usr/bin/env python3
"""Small aioquic throughput client used by the PDS Mininet runner."""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import resource
import ssl
import time
import traceback
from functools import partial
from pathlib import Path

from aioquic.asyncio import connect
from aioquic.asyncio.protocol import QuicConnectionProtocol
from aioquic.quic.configuration import QuicConfiguration
from aioquic.quic.events import ConnectionTerminated, HandshakeCompleted, StreamDataReceived


DEFAULT_DEBUG_LOG = Path("/tmp/pds_quic_debug.log")
DEFAULT_MAX_BUFFERED_BYTES = 8 * 1024 * 1024
BACKPRESSURE_SLEEP_S = 0.002


def append_debug_log(path: Path, message: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime())
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(f"{timestamp} {message}\n")
        handle.flush()


def current_rss_mib() -> float:
    # Linux reports ru_maxrss in KiB.
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0


def write_sender_state_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return

    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


class ThroughputClientProtocol(QuicConnectionProtocol):
    def __init__(
        self,
        *args,
        connect_started_at: float | None = None,
        debug_log_path: Path = DEFAULT_DEBUG_LOG,
        **kwargs,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.connect_started_at = connect_started_at
        self.handshake_at: float | None = None
        self.response_received = asyncio.Event()
        self.debug_log_path = debug_log_path
        self.debug("client protocol initialised")

    def debug(self, message: str) -> None:
        append_debug_log(self.debug_log_path, message)

    def _buffered_stream_bytes(self, stream_id: int) -> int:
        streams = getattr(self._quic, "_streams", {})
        stream = streams.get(stream_id)
        if stream is None:
            return 0
        sender = stream.sender
        return max(sender._buffer_stop - sender._buffer_start, 0)

    def _sender_state_sample(
        self,
        *,
        started_at_wall: float,
        started_at: float,
        now: float,
        stream_id: int,
    ) -> dict | None:
        loss = getattr(self._quic, "_loss", None)
        max_datagram_size = getattr(self._quic, "_max_datagram_size", None)
        if loss is None or not max_datagram_size:
            return None

        congestion_window_bytes = int(getattr(loss, "congestion_window", 0) or 0)
        bytes_in_flight = int(getattr(loss, "bytes_in_flight", 0) or 0)
        buffered_stream_bytes = self._buffered_stream_bytes(stream_id)
        relative_time_s = round(now - started_at, 6)
        return {
            "timestamp": round(started_at_wall + relative_time_s, 6),
            "relative_time_s": relative_time_s,
            "congestion_window_bytes": congestion_window_bytes,
            "congestion_window_datagrams": round(
                congestion_window_bytes / max_datagram_size, 6
            ),
            "bytes_in_flight": bytes_in_flight,
            "bytes_in_flight_datagrams": round(
                bytes_in_flight / max_datagram_size, 6
            ),
            "buffered_stream_bytes": buffered_stream_bytes,
            "max_datagram_size": max_datagram_size,
        }

    def quic_event_received(self, event) -> None:
        if isinstance(event, HandshakeCompleted):
            self.handshake_at = time.monotonic()
            self.debug("handshake completed")
        elif isinstance(event, StreamDataReceived) and event.end_stream:
            self.debug("received end-of-stream response from server")
            self.response_received.set()
        elif isinstance(event, ConnectionTerminated):
            self.debug(
                "connection terminated "
                f"error_code={event.error_code} frame_type={event.frame_type} "
                f"reason={event.reason_phrase!r}"
            )

    async def send_for_duration(
        self,
        duration: float,
        interval: float,
        chunk_size: int,
        max_buffered_bytes: int,
        payload_file: Path | None = None,
        state_out: Path | None = None,
    ) -> dict:
        stream_id = self._quic.get_next_available_stream_id(is_unidirectional=False)
        payload_handle = None
        payload_size_bytes = None
        if payload_file is not None:
            payload_handle = payload_file.open("rb")
            payload_size_bytes = payload_file.stat().st_size
        started_at_wall = time.time()
        started_at = time.monotonic()
        deadline = started_at + duration
        next_interval = started_at + interval
        total_bytes = 0
        interval_bytes = 0
        intervals = []
        blocked_count = 0
        buffer_wait_count = 0
        pending_payload = None
        max_buffered_bytes_seen = 0
        last_backpressure_log_at = started_at
        sender_state_samples: list[dict] = []

        try:
            self.debug(
                "starting send loop "
                f"duration_s={duration} interval_s={interval} chunk_size={chunk_size} "
                f"max_buffered_bytes={max_buffered_bytes} payload_file={payload_file!s}"
            )
            while time.monotonic() < deadline:
                now = time.monotonic()
                if now >= next_interval:
                    elapsed_interval = max(now - (next_interval - interval), 0.001)
                    buffered_bytes = self._buffered_stream_bytes(stream_id)
                    max_buffered_bytes_seen = max(
                        max_buffered_bytes_seen, buffered_bytes
                    )
                    sender_state = self._sender_state_sample(
                        started_at_wall=started_at_wall,
                        started_at=started_at,
                        now=now,
                        stream_id=stream_id,
                    )
                    if sender_state is not None:
                        sender_state_samples.append(sender_state)
                    intervals.append(
                        {
                            "start": round(next_interval - interval - started_at, 6),
                            "end": round(now - started_at, 6),
                            "seconds": round(elapsed_interval, 6),
                            "bytes": interval_bytes,
                            "bits_per_second": (interval_bytes * 8.0) / elapsed_interval,
                        }
                    )
                    self.debug(
                        "interval "
                        f"elapsed_s={now - started_at:.3f} bytes={interval_bytes} "
                        f"buffered_bytes={buffered_bytes} rss_mib={current_rss_mib():.1f} "
                        f"blocked_count={blocked_count} buffer_wait_count={buffer_wait_count}"
                    )
                    interval_bytes = 0
                    next_interval = now + interval

                buffered_bytes = self._buffered_stream_bytes(stream_id)
                max_buffered_bytes_seen = max(max_buffered_bytes_seen, buffered_bytes)
                if buffered_bytes >= max_buffered_bytes:
                    buffer_wait_count += 1
                    if (now - last_backpressure_log_at) >= 1.0:
                        self.debug(
                            "backpressure wait "
                            f"elapsed_s={now - started_at:.3f} buffered_bytes={buffered_bytes} "
                            f"rss_mib={current_rss_mib():.1f}"
                        )
                        last_backpressure_log_at = now
                    await asyncio.sleep(BACKPRESSURE_SLEEP_S)
                    continue

                if pending_payload is None:
                    pending_payload = self._read_payload_chunk(
                        payload_handle, chunk_size
                    )
                try:
                    self._quic.send_stream_data(
                        stream_id, pending_payload, end_stream=False
                    )
                    total_bytes += len(pending_payload)
                    interval_bytes += len(pending_payload)
                    pending_payload = None
                    self.transmit()
                except BufferError:
                    blocked_count += 1
                    await asyncio.sleep(0.002)
                    continue

                # Yield every iteration so aioquic can flush datagrams and process ACKs.
                await asyncio.sleep(0)
        finally:
            if payload_handle is not None:
                payload_handle.close()

        self._quic.send_stream_data(stream_id, b"", end_stream=True)
        self.transmit()
        transfer_finished_at = time.monotonic()
        self.debug(
            "send loop finished "
            f"elapsed_s={transfer_finished_at - started_at:.3f} total_bytes={total_bytes} "
            f"max_buffered_bytes_seen={max_buffered_bytes_seen} "
            f"rss_mib={current_rss_mib():.1f}"
        )
        final_sender_state = self._sender_state_sample(
            started_at_wall=started_at_wall,
            started_at=started_at,
            now=transfer_finished_at,
            stream_id=stream_id,
        )
        if final_sender_state is not None:
            sender_state_samples.append(final_sender_state)

        try:
            await asyncio.wait_for(self.response_received.wait(), timeout=5)
        except asyncio.TimeoutError:
            self.debug("timeout waiting for server response after FIN")
            pass

        finished_at = time.monotonic()
        if interval_bytes:
            intervals.append(
                {
                    "start": round(max(next_interval - interval - started_at, 0.0), 6),
                    "end": round(transfer_finished_at - started_at, 6),
                    "seconds": round(
                        max(transfer_finished_at - (next_interval - interval), 0.001),
                        6,
                    ),
                    "bytes": interval_bytes,
                    "bits_per_second": (interval_bytes * 8.0)
                    / max(transfer_finished_at - (next_interval - interval), 0.001),
                }
            )

        active_duration = max(transfer_finished_at - started_at, 0.001)
        if state_out is not None:
            write_sender_state_csv(state_out, sender_state_samples)

        max_congestion_window_bytes = max(
            (row["congestion_window_bytes"] for row in sender_state_samples),
            default=None,
        )
        max_bytes_in_flight = max(
            (row["bytes_in_flight"] for row in sender_state_samples),
            default=None,
        )
        return {
            "status": "ok",
            "implementation": "aioquic",
            "role": "client",
            "started_at_unix": started_at_wall,
            "duration_s": active_duration,
            "response_wait_s": max(finished_at - transfer_finished_at, 0.0),
            "handshake_time_s": (
                round(
                    self.handshake_at - (self.connect_started_at or started_at),
                    6,
                )
                if self.handshake_at is not None
                else None
            ),
            "bytes_sent": total_bytes,
            "payload_file": str(payload_file) if payload_file else None,
            "payload_size_bytes": payload_size_bytes,
            "blocked_count": blocked_count,
            "buffer_wait_count": buffer_wait_count,
            "max_buffered_bytes": max_buffered_bytes_seen,
            "max_congestion_window_bytes": max_congestion_window_bytes,
            "max_congestion_window_datagrams": (
                round(
                    max(
                        row["congestion_window_datagrams"]
                        for row in sender_state_samples
                    ),
                    6,
                )
                if sender_state_samples
                else None
            ),
            "max_bytes_in_flight": max_bytes_in_flight,
            "sender_state_sample_count": len(sender_state_samples),
            "sender_state_file": str(state_out) if state_out else None,
            "throughput_mbps": (total_bytes * 8.0) / active_duration / 1_000_000.0,
            "intervals": intervals,
        }

    @staticmethod
    def _read_payload_chunk(payload_handle, chunk_size: int) -> bytes:
        if payload_handle is None:
            return b"x" * chunk_size

        payload = payload_handle.read(chunk_size)
        if payload:
            return payload

        payload_handle.seek(0)
        payload = payload_handle.read(chunk_size)
        if not payload:
            raise ValueError("Payload file is empty")
        return payload


def build_config() -> QuicConfiguration:
    configuration = QuicConfiguration(is_client=True, alpn_protocols=["pds-quic"])
    configuration.verify_mode = ssl.CERT_NONE
    configuration.max_data = 64 * 1024 * 1024
    configuration.max_stream_data = 64 * 1024 * 1024
    return configuration


async def run_client(args: argparse.Namespace) -> dict:
    configuration = build_config()
    connect_started_at = time.monotonic()
    async with connect(
        args.host,
        args.port,
        configuration=configuration,
        create_protocol=partial(
            ThroughputClientProtocol,
            connect_started_at=connect_started_at,
            debug_log_path=Path(args.debug_log),
        ),
        wait_connected=True,
    ) as protocol:
        assert isinstance(protocol, ThroughputClientProtocol)
        return await protocol.send_for_duration(
            duration=args.duration,
            interval=args.interval,
            chunk_size=args.chunk_size,
            max_buffered_bytes=args.max_buffered_bytes,
            payload_file=Path(args.payload_file) if args.payload_file else None,
            state_out=Path(args.state_out) if args.state_out else None,
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run aioquic throughput client")
    parser.add_argument("--host", default="10.67.2.2")
    parser.add_argument("--port", type=int, default=4433)
    parser.add_argument("--duration", type=float, default=60.0)
    parser.add_argument("--interval", type=float, default=0.5)
    parser.add_argument("--chunk-size", type=int, default=16384)
    parser.add_argument("--payload-file")
    parser.add_argument("--out")
    parser.add_argument("--state-out")
    parser.add_argument("--debug-log", default=str(DEFAULT_DEBUG_LOG))
    parser.add_argument(
        "--max-buffered-bytes",
        type=int,
        default=DEFAULT_MAX_BUFFERED_BYTES,
    )
    return parser.parse_args()


if __name__ == "__main__":
    arguments = parse_args()
    try:
        payload = asyncio.run(run_client(arguments))
    except Exception as exc:  # noqa: BLE001 - persisted for experiment debugging
        append_debug_log(
            Path(arguments.debug_log),
            f"client exception {exc!r}\n{traceback.format_exc()}",
        )
        payload = {
            "status": "error",
            "implementation": "aioquic",
            "error": repr(exc),
            "traceback": traceback.format_exc(),
        }

    if arguments.out:
        output_path = Path(arguments.out)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
    print(json.dumps(payload), flush=True)
