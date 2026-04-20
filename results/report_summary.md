# Experiment Summary

This file is generated from raw experiment artifacts. Use the notebooks for
interactive inspection and the PNG files in `results/plots` for report-ready
figures.

The median table uses current run-id artifacts only and excludes skipped or
failed runs. QUIC rows marked `partial_ok` mean the client did not emit a
complete JSON result, but the server-side QUIC receiver recorded bytes and
throughput.

## Median Results

| Scenario | Algorithm | Runs | Throughput (Mbps) | Goodput (Mbps) | Goodput Ratio | Recovery (s) | Retrans Ratio | TCP RTT p95 (ms) | Loaded RTT p95 (ms) | Loaded RTT max (ms) | Loaded Jitter (ms) | Ping Loss | CWND max |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| bufferbloat | bbr | 3 | 9.313 | 9.313 | 0.995 | 3.500 | 0.002 | 84.252 | 105.000 | 111.000 | 13.677 | 0.006 | 114.000 |
| bufferbloat | cubic | 3 | 9.074 | 9.074 | 1.000 | 0.500 | 0.213 | 8171.592 | 8160.000 | 9165.000 | 2690.897 | 0.050 | 10272.000 |
| bufferbloat | quic | 3 | 2.228 | 2.228 | - | - | - | - | 119.000 | 144.000 | 27.762 | 0.000 | - |
| bufferbloat | reno | 3 | 9.076 | 9.076 | 1.000 | 0.500 | 0.242 | 8797.284 | 8802.000 | 9914.000 | 2453.853 | 0.058 | 15212.000 |
| starlink | bbr | 3 | 40.579 | 40.579 | 0.992 | 0.000 | 0.040 | 1047.986 | 767.000 | 1005.000 | 124.594 | 0.021 | 10899.000 |
| starlink | cubic | 3 | 0.736 | 0.736 | 0.937 | 3.500 | 0.012 | 374.300 | 714.000 | 745.000 | 106.170 | 0.018 | 142.000 |
| starlink | quic | 3 | 0.036 | 0.036 | - | - | - | - | 699.000 | 753.000 | 98.682 | 0.021 | - |
| starlink | reno | 3 | 0.304 | 0.304 | 0.789 | 0.041 | 0.026 | 375.507 | 712.000 | 750.000 | 103.346 | 0.029 | 253.000 |
| wifi | bbr | 3 | 45.370 | 45.370 | 0.997 | 0.000 | 0.011 | 37.870 | 42.300 | 57.100 | 6.781 | 0.069 | 261.000 |
| wifi | cubic | 3 | 3.084 | 3.084 | 0.998 | 1.013 | 0.138 | 18.608 | 25.400 | 27.000 | 2.383 | 0.086 | 19.000 |
| wifi | quic | 3 | 0.305 | 0.305 | - | - | - | - | 25.900 | 27.600 | 2.610 | 0.075 | - |
| wifi | reno | 3 | 3.464 | 3.464 | 0.995 | 0.001 | 0.132 | 19.559 | 25.000 | 27.200 | 2.536 | 0.069 | 25.000 |

## Run Status

| Scenario | Algorithm | Run | Status | Implementation | Result JSON |
|---|---|---:|---|---|---|
| bufferbloat | bbr | 1 | ok | - | results/raw/bufferbloat/bbr/run_1/result.json |
| bufferbloat | bbr | 2 | ok | - | results/raw/bufferbloat/bbr/run_2/result.json |
| bufferbloat | bbr | 3 | ok | - | results/raw/bufferbloat/bbr/run_3/result.json |
| bufferbloat | cubic | 1 | ok | - | results/raw/bufferbloat/cubic/run_1/result.json |
| bufferbloat | cubic | 2 | ok | - | results/raw/bufferbloat/cubic/run_2/result.json |
| bufferbloat | cubic | 3 | ok | - | results/raw/bufferbloat/cubic/run_3/result.json |
| bufferbloat | quic | 1 | partial_ok | aioquic | results/raw/bufferbloat/quic/run_1/result.json |
| bufferbloat | quic | 2 | partial_ok | aioquic | results/raw/bufferbloat/quic/run_2/result.json |
| bufferbloat | quic | 3 | partial_ok | aioquic | results/raw/bufferbloat/quic/run_3/result.json |
| bufferbloat | reno | 1 | ok | - | results/raw/bufferbloat/reno/run_1/result.json |
| bufferbloat | reno | 2 | ok | - | results/raw/bufferbloat/reno/run_2/result.json |
| bufferbloat | reno | 3 | ok | - | results/raw/bufferbloat/reno/run_3/result.json |
| starlink | bbr | 1 | ok | - | results/raw/starlink/bbr/run_1/result.json |
| starlink | bbr | 2 | ok | - | results/raw/starlink/bbr/run_2/result.json |
| starlink | bbr | 3 | ok | - | results/raw/starlink/bbr/run_3/result.json |
| starlink | cubic | 1 | ok | - | results/raw/starlink/cubic/run_1/result.json |
| starlink | cubic | 2 | ok | - | results/raw/starlink/cubic/run_2/result.json |
| starlink | cubic | 3 | ok | - | results/raw/starlink/cubic/run_3/result.json |
| starlink | quic | 1 | partial_ok | aioquic | results/raw/starlink/quic/run_1/result.json |
| starlink | quic | 2 | partial_ok | aioquic | results/raw/starlink/quic/run_2/result.json |
| starlink | quic | 3 | partial_ok | aioquic | results/raw/starlink/quic/run_3/result.json |
| starlink | reno | 1 | ok | - | results/raw/starlink/reno/run_1/result.json |
| starlink | reno | 2 | ok | - | results/raw/starlink/reno/run_2/result.json |
| starlink | reno | 3 | ok | - | results/raw/starlink/reno/run_3/result.json |
| wifi | bbr | 1 | ok | - | results/raw/wifi/bbr/run_1/result.json |
| wifi | bbr | 2 | ok | - | results/raw/wifi/bbr/run_2/result.json |
| wifi | bbr | 3 | ok | - | results/raw/wifi/bbr/run_3/result.json |
| wifi | cubic | 1 | ok | - | results/raw/wifi/cubic/run_1/result.json |
| wifi | cubic | 2 | ok | - | results/raw/wifi/cubic/run_2/result.json |
| wifi | cubic | 3 | ok | - | results/raw/wifi/cubic/run_3/result.json |
| wifi | quic | 1 | partial_ok | aioquic | results/raw/wifi/quic/run_1/result.json |
| wifi | quic | 2 | partial_ok | aioquic | results/raw/wifi/quic/run_2/result.json |
| wifi | quic | 3 | partial_ok | aioquic | results/raw/wifi/quic/run_3/result.json |
| wifi | reno | 1 | ok | - | results/raw/wifi/reno/run_1/result.json |
| wifi | reno | 2 | ok | - | results/raw/wifi/reno/run_2/result.json |
| wifi | reno | 3 | ok | - | results/raw/wifi/reno/run_3/result.json |

## Notes For The Written Report

- Use TCP CWND plots only for Reno, CUBIC, and BBR where available.
- Use QUIC throughput, handshake, RTT/loss/qlog data if available.
- Explain QUIC congestion-control mode explicitly; aioquic fallback is
  not a like-for-like CUBIC/BBR comparison.
- If BBR is missing from the median table, it was unavailable in the
  current kernel and must not be claimed as a current-run result.
- For bufferbloat, prefer loaded RTT p95/max over throughput as the main
  evidence.