# QUIC Runtime Notes

The test runner executes QUIC endpoints inside Mininet namespaces to ensure
TCP and QUIC share the exact same network path.

Expected binaries:

- /app/quic/bin/quic-server
- /app/quic/bin/quic-client

Expected behavior:

- If binaries exist, packets are captured under
  `results/raw/<scenario>/quic/run_<n>/capture.pcap`.
- If binaries are missing, the runner falls back to the included aioquic
  throughput client/server:
  - `/app/quic/aioquic_server.py`
  - `/app/quic/aioquic_client.py`
- aioquic results are stored in
  `results/raw/<scenario>/quic/run_<n>/result.json`.
- The aioquic fallback reads from the same generated sparse payload file as the
  TCP tests when `mininet/test_runner.py` passes `--payload-file`.
- If the aioquic client does not emit complete JSON but the server records
  bytes, the run is marked `partial_ok` and throughput is taken from
  `server_metrics`.

Document the active QUIC congestion-control mode in your report, especially
when it is not equivalent to the TCP algorithm under comparison.

The aioquic fallback is meant to keep the TCP-vs-QUIC path comparison runnable.
It should be described as "aioquic default congestion-control behavior" unless
you replace it with a QUIC stack where the active CC mode is explicit.
