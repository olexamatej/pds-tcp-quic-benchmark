#!/usr/bin/env python3
"""Small aioquic sink server used by the PDS Mininet runner."""

from __future__ import annotations

import argparse
import asyncio
import json
import signal
import time
from datetime import datetime, timedelta, timezone
from ipaddress import ip_address
from pathlib import Path

from aioquic.asyncio import serve
from aioquic.asyncio.protocol import QuicConnectionProtocol
from aioquic.quic.configuration import QuicConfiguration
from aioquic.quic.events import HandshakeCompleted, StreamDataReceived
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID


class Metrics:
    def __init__(self) -> None:
        self.started_at_wall = time.time()
        self.started_at = time.monotonic()
        self.first_byte_at: float | None = None
        self.last_byte_at: float | None = None
        self.handshake_at: float | None = None
        self.bytes_received = 0
        self.streams_completed = 0

    def record_handshake(self) -> None:
        if self.handshake_at is None:
            self.handshake_at = time.monotonic()

    def record_bytes(self, count: int) -> None:
        now = time.monotonic()
        if self.first_byte_at is None:
            self.first_byte_at = now
        self.last_byte_at = now
        self.bytes_received += count

    def record_stream_end(self) -> None:
        self.streams_completed += 1

    def to_dict(self) -> dict:
        end = self.last_byte_at or time.monotonic()
        active_duration = max(end - (self.first_byte_at or self.started_at), 0.001)
        return {
            "status": "ok",
            "implementation": "aioquic",
            "role": "server",
            "started_at_unix": self.started_at_wall,
            "duration_s": active_duration,
            "handshake_time_s": (
                round(self.handshake_at - self.started_at, 6)
                if self.handshake_at is not None
                else None
            ),
            "bytes_received": self.bytes_received,
            "streams_completed": self.streams_completed,
            "throughput_mbps": (self.bytes_received * 8.0) / active_duration / 1_000_000.0,
        }


METRICS = Metrics()


class SinkProtocol(QuicConnectionProtocol):
    """Receive stream bytes and ACK stream completion."""

    def quic_event_received(self, event) -> None:
        if isinstance(event, HandshakeCompleted):
            METRICS.record_handshake()
        elif isinstance(event, StreamDataReceived):
            METRICS.record_bytes(len(event.data))
            if event.end_stream:
                METRICS.record_stream_end()
                self._quic.send_stream_data(event.stream_id, b"ok", end_stream=True)
                self.transmit()


def ensure_certificate(cert_path: Path, key_path: Path, host: str) -> None:
    """Create a short-lived self-signed certificate if one is missing."""
    if cert_path.exists() and key_path.exists():
        return

    cert_path.parent.mkdir(parents=True, exist_ok=True)
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name(
        [
            x509.NameAttribute(NameOID.COUNTRY_NAME, "CZ"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "PDS"),
            x509.NameAttribute(NameOID.COMMON_NAME, host),
        ]
    )

    alt_names: list[x509.GeneralName] = [x509.DNSName("localhost")]
    try:
        alt_names.append(x509.IPAddress(ip_address(host)))
    except ValueError:
        alt_names.append(x509.DNSName(host))

    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(private_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(datetime.now(timezone.utc) - timedelta(days=1))
        .not_valid_after(datetime.now(timezone.utc) + timedelta(days=30))
        .add_extension(x509.SubjectAlternativeName(alt_names), critical=False)
        .sign(private_key, hashes.SHA256())
    )

    with open(key_path, "wb") as handle:
        handle.write(
            private_key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.TraditionalOpenSSL,
                encryption_algorithm=serialization.NoEncryption(),
            )
        )

    with open(cert_path, "wb") as handle:
        handle.write(cert.public_bytes(serialization.Encoding.PEM))


def build_config(cert_path: Path, key_path: Path) -> QuicConfiguration:
    config = QuicConfiguration(is_client=False, alpn_protocols=["pds-quic"])
    config.load_cert_chain(str(cert_path), str(key_path))
    config.max_data = 64 * 1024 * 1024
    config.max_stream_data = 64 * 1024 * 1024
    return config


async def run_server(args: argparse.Namespace) -> None:
    cert_path = Path(args.cert)
    key_path = Path(args.key)
    ensure_certificate(cert_path, key_path, args.host)

    configuration = build_config(cert_path, key_path)
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop_event.set)

    server = await serve(
        args.host,
        args.port,
        configuration=configuration,
        create_protocol=SinkProtocol,
    )

    try:
        await asyncio.wait_for(stop_event.wait(), timeout=args.duration)
    except asyncio.TimeoutError:
        pass
    finally:
        server.close()
        output_path = Path(args.out)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as handle:
            json.dump(METRICS.to_dict(), handle, indent=2)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run aioquic sink server")
    parser.add_argument("--host", default="10.67.2.2")
    parser.add_argument("--port", type=int, default=4433)
    parser.add_argument("--duration", type=float, default=120.0)
    parser.add_argument("--out", default="/tmp/pds_quic_server.json")
    parser.add_argument("--cert", default="/tmp/pds_quic_cert.pem")
    parser.add_argument("--key", default="/tmp/pds_quic_key.pem")
    return parser.parse_args()


if __name__ == "__main__":
    asyncio.run(run_server(parse_args()))
