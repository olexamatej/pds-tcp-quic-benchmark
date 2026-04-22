# PDS Transport Protocol Comparison

This project benchmarks TCP congestion control (Reno, CUBIC, BBR) and QUIC
under adverse network conditions in Mininet.

## Implemented Scope

- Mininet topology: 2 hosts + 1 router.
- Scenarios: WiFi, Starlink-like RTT/jitter, Bufferbloat.
- Automated runs for TCP Reno/CUBIC/BBR and QUIC.
- Packet capture per scenario and algorithm.
- Large sparse payload file used as the transfer source.
- TCP CWND capture and plotting in segments.
- QUIC sender-state capture for the aioquic fallback path.
- Recovery-time probe (short induced loss burst).
- Latency-under-load capture with ping CSVs.
- Run-id based result folders for repeated experiments.
- Analysis scripts for CWND and pcap statistics.
- Jupyter notebooks for visual inspection.

## Project Structure

- `docker-compose.yml`: Mininet runtime container.
- `infrastructure/Dockerfile.mininet`: runtime image with Mininet and tools.
- `mininet/topology.py`: topology and scenario setup.
- `mininet/test_runner.py`: orchestrates all experiments.
- `mininet/cwnd_monitor.py`: captures CWND from `ss`.
- `quic/quic_client.py`: runs QUIC in Mininet namespaces.
- `quic/aioquic_client.py`: fallback QUIC throughput client.
- `quic/aioquic_server.py`: fallback QUIC sink server.
- `analysis/aggregate_results.py`: creates run and median CSV summaries.
- `analysis/plot_results.py`: creates summary bars and scenario timeline plots.
- `analysis/plot_cwnd.py`: generates TCP CWND and QUIC sender-state plots.
- `analysis/analyze_pcap.py`: extracts pcap-level metrics via tshark.
- `analysis/generate_report.py`: generates summary markdown from results.

## Requirements

- Docker with `docker compose` plugin.
- Linux host (Mininet uses host networking and privileged mode).

## Usage

### 1. Build and start

```bash
make setup
```

### 2. Run all scenarios

```bash
make test
```

`make test` is the canonical paper-grade workflow: one fresh 180 s run per
scenario/algorithm cell, with the loss burst at 60 s and existing `run_*`
directories for the selected cells replaced first.

For the older exploratory 600 s workflow:

```bash
make test-long
```

For a fast smoke test:

```bash
make test-short
```

For a quicker measurement run that still includes the recovery probe:

```bash
make quick
```

For one fresh run that also rebuilds graphs and the markdown summary:

```bash
make make-final
```

`make test-final` remains as a compatibility alias for `make test`.

### 3. Validate scenario emulation

```bash
make validate
```

### 4. Generate summaries and plots

```bash
make aggregate
make pcap
make plots
make report
```

For the full graph pipeline, including parallel pcap analysis:

```bash
make graphs
```

`make pcap`, `make report`, and `make graphs` use `PCAP_JOBS=auto` by default,
which runs up to 4 pcap scans in parallel. Override it if needed:

```bash
make graphs PCAP_JOBS=2
make pcap PCAP_JOBS=8
```

### 5. Open notebooks

```bash
make notebooks
```

Open http://localhost:8888/lab

### 6. Cleanup

```bash
make clean
```

## Results Layout

Generated artifacts are placed under `results/`. New runs use this layout:

- `results/raw/<scenario>/<algorithm>/run_<n>/result.json`
- `results/raw/<scenario>/<algorithm>/run_<n>/capture.pcap`
- `results/raw/<scenario>/<algorithm>/run_<n>/metadata.json`
- `results/raw/<scenario>/<algorithm>/run_<n>/ping.csv`
- `results/raw/<scenario>/<algorithm>/run_<n>/cwnd.csv` (TCP only, segments)
- `results/raw/<scenario>/quic/run_<n>/quic_sender_state.csv` (aioquic only)
- `results/payload/transfer_payload.bin` (sparse generated transfer source)
- `results/summary_runs.csv`
- `results/summary_medians.csv`
- `results/pcap_summary.json`
- `results/plots/cwnd_<scenario>_run_<n>.png`
- `results/plots/quic_sender_state_<scenario>_run_<n>.png`
- `results/plots/scenario_timeline_<scenario>_run_<n>.png`
- `results/plots/throughput_median.png`
- `results/plots/recovery_time_median.png`
- `results/plots/latency_under_load_p95.png`
- `results/report_summary.md`

The analysis scripts can still read the older flat layout, but current
summaries and plots use only `run_<n>` artifacts by default. Pass
`--include-legacy` to the analysis scripts only when you intentionally want to
compare old exploratory artifacts.

## Transfer Payload

Before tests start, the runner creates a sparse payload file at
`results/payload/transfer_payload.bin`. The default apparent size is 2048 MiB,
but because it is sparse it should consume very little real disk space.

TCP `iperf3` reads from this file using `--file`, so TCP runs are not just
anonymous generated traffic. The aioquic fallback also reads chunks from the
same payload file and records the payload metadata in its client result.

For the main benchmark, the payload should not finish before the configured
duration. The experiment measures sustained behavior, recovery after an induced
loss burst, CWND evolution, and latency under load. If the file finishes early,
those time windows become uneven across algorithms. Use a smaller payload only
for a quick visual demo of "a file was transferred".

Override the size if needed:

```bash
docker compose exec -e PYTHONPATH=/app mininet \
  python3 mininet/test_runner.py --duration 180 --runs 1 --loss-burst-second 60 --replace-existing-runs --payload-size-mib 1024
```

## QUIC Runtime

The QUIC runner first looks for external executables:

- `/app/quic/bin/quic-server`
- `/app/quic/bin/quic-client`

If they are missing, the runner falls back to the included aioquic client/server
so QUIC results are still generated inside the same Mininet path. Document the
active QUIC congestion-control mode in the report; aioquic fallback should be
treated as a QUIC stack comparison, not a like-for-like CUBIC/BBR CC match.

When aioquic fallback is active, the client also records `quic_sender_state.csv`
with its internal congestion window and bytes-in-flight time series. These are
useful for QUIC-specific sender-state plots, but they are not directly
interchangeable with Linux TCP CWND from `ss`.

If the aioquic client does not emit complete JSON but the server records bytes,
the run is reported as `partial_ok` and throughput is taken from
`server_metrics`.

## BBR Runtime

The runner checks `net.ipv4.tcp_available_congestion_control` before each TCP
test. For BBR it also tries to load `tcp_bbr` and set `net.core.default_qdisc=fq`.
If the host kernel still does not expose BBR, the BBR cell is marked `skipped`
and excluded from median plots. Do not use legacy BBR artifacts as current-run
evidence unless you explicitly regenerate summaries with `--include-legacy`.
