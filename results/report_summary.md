# Experiment Summary

This file is generated from raw experiment artifacts. Use the notebooks for
interactive inspection and the PNG files in `results/plots` for report-ready
figures.

The current-run table uses completed run artifacts only and excludes skipped or
failed runs. QUIC rows marked `partial_ok` mean the client did not emit a
complete JSON result, but the server-side QUIC receiver recorded bytes and
throughput.

## Current Run Results

| Scenario | Algorithm | Runs | Throughput (Mbps) | Goodput (Mbps) | Goodput Ratio | Recovery (s) | Retrans Ratio | TCP RTT p95 (ms) | Loaded RTT p95 (ms) | Loaded RTT max (ms) | Loaded Jitter (ms) | Ping Loss | CWND max (segments) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| bufferbloat | bbr | 1 | 9.318 | 9.318 | 0.995 | 0.000 | 0.002 | 84.067 | 104.000 | 112.000 | 13.296 | 0.003 | 116.000 |
| bufferbloat | cubic | 1 | 9.073 | 9.073 | 1.000 | 0.001 | 0.214 | 8156.101 | 8151.000 | 8899.000 | 2727.710 | 0.062 | 10836.000 |
| bufferbloat | quic | 1 | 9.298 | 9.298 | 1.000 | 0.133 | - | - | 496.000 | 523.000 | 120.412 | 0.005 | - |
| bufferbloat | reno | 1 | 9.077 | 9.077 | 1.000 | 1.000 | 0.242 | 8809.279 | 8837.000 | 10613.000 | 2371.686 | 0.073 | 15018.000 |
| starlink | bbr | 1 | 40.442 | 40.442 | 0.996 | 0.000 | 0.048 | 1084.711 | 776.000 | 963.000 | 101.340 | 0.028 | 12500.000 |
| starlink | cubic | 1 | 0.786 | 0.786 | 0.902 | 1.501 | 0.016 | 373.786 | 705.000 | 745.000 | 77.779 | 0.022 | 263.000 |
| starlink | quic | 1 | 0.176 | 0.176 | 0.330 | 0.131 | - | - | 711.000 | 751.000 | 86.950 | 0.021 | - |
| starlink | reno | 1 | 0.303 | 0.303 | 0.946 | 2.501 | 0.025 | 373.699 | 704.000 | 743.000 | 83.016 | 0.014 | 82.000 |
| wifi | bbr | 1 | 46.265 | 46.265 | 0.997 | 2.000 | 0.010 | 59.115 | 46.300 | 52.700 | 7.750 | 0.073 | 290.000 |
| wifi | cubic | 1 | 3.153 | 3.153 | 0.996 | 0.001 | 0.086 | 15.163 | 24.300 | 26.300 | 2.356 | 0.073 | 29.000 |
| wifi | quic | 1 | 2.255 | 2.255 | 1.000 | 0.128 | - | - | 24.200 | 62.900 | 3.378 | 0.093 | - |
| wifi | reno | 1 | 3.432 | 3.432 | 0.995 | 1.501 | 0.100 | 18.621 | 24.500 | 41.300 | 2.690 | 0.113 | 33.000 |

## Run Status

| Scenario | Algorithm | Run | Status | Implementation | Result JSON |
|---|---|---:|---|---|---|
| bufferbloat | bbr | 1 | ok | - | results/raw/bufferbloat/bbr/run_1/result.json |
| bufferbloat | cubic | 1 | ok | - | results/raw/bufferbloat/cubic/run_1/result.json |
| bufferbloat | quic | 1 | ok | aioquic | results/raw/bufferbloat/quic/run_1/result.json |
| bufferbloat | reno | 1 | ok | - | results/raw/bufferbloat/reno/run_1/result.json |
| starlink | bbr | 1 | ok | - | results/raw/starlink/bbr/run_1/result.json |
| starlink | cubic | 1 | ok | - | results/raw/starlink/cubic/run_1/result.json |
| starlink | quic | 1 | ok | aioquic | results/raw/starlink/quic/run_1/result.json |
| starlink | reno | 1 | ok | - | results/raw/starlink/reno/run_1/result.json |
| wifi | bbr | 1 | ok | - | results/raw/wifi/bbr/run_1/result.json |
| wifi | cubic | 1 | ok | - | results/raw/wifi/cubic/run_1/result.json |
| wifi | quic | 1 | ok | aioquic | results/raw/wifi/quic/run_1/result.json |
| wifi | reno | 1 | ok | - | results/raw/wifi/reno/run_1/result.json |

## Key Takeaways

- Wi-Fi: BBR reaches 46.265 Mbps, while Reno and CUBIC stay near 3.432 and 3.153 Mbps. This is mainly a path-utilization difference under random loss, not a latency one.
- Starlink-like: BBR is the only TCP algorithm that meaningfully fills the long path in the current run, at 40.442 Mbps versus 0.786 Mbps for CUBIC and 0.303 Mbps for Reno.
- Bufferbloat: throughput stays close to line rate for all algorithms, but loaded RTT p95 is 104.000 ms for BBR versus 8151.000 ms for CUBIC and 8837.000 ms for Reno. This is the clearest latency-under-load result.
- TCP CWND values are reported in segments. The largest observed TCP window in the current dataset is 15018.000 segments (bufferbloat / RENO).
- QUIC sender state, where available, should be read from the separate aioquic sender-state plots rather than from the TCP CWND figures.

## Notes For The Written Report

- TCP CWND plots use segments, derived from Linux `ss` output.
- QUIC sender-state plots use aioquic internal congestion window and
  bytes-in-flight metrics and are not directly interchangeable with TCP
  CWND figures.
- Explain QUIC congestion-control mode explicitly; aioquic fallback is
  not a like-for-like CUBIC/BBR comparison.
- If BBR is missing from the results table, it was unavailable in the
  current kernel and must not be claimed as a current-run result.
- For bufferbloat, prefer end-to-end RTT under load and the time-series
  scenario timeline over throughput alone.