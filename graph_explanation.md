# Graph Explanation

This file explains every graph currently generated under `results/plots`.

The current data comes from the run-id layout under `results/raw/<scenario>/<algorithm>/run_<n>/`.
Legacy flat artifacts are ignored unless an analysis command is explicitly run
with `--include-legacy`.

Important interpretation notes:

- BBR is now present in the current run set.
- QUIC uses the aioquic fallback in these results. Its rows are marked
  `partial_ok`, meaning the server measured bytes and throughput even though the
  client did not emit complete JSON.
- TCP retransmission, TCP RTT, and CWND graphs are TCP-only. QUIC does not expose
  those kernel TCP metrics.
- For bufferbloat, latency-under-load is more important than raw throughput.
  Reno and CUBIC can reach line rate while producing multi-second queueing delay.

## Throughput

### `throughput_median.png`

![Median throughput by scenario](./results/plots/throughput_median.png)

Median throughput in Mbps for each scenario and algorithm. Higher is better, but
this graph must be read together with latency-under-load.

Current result:

- Bufferbloat: Reno, CUBIC, and BBR are all close to line rate around 9 Mbps;
  QUIC is lower.
- Starlink: BBR is much higher than Reno/CUBIC/QUIC in this run.
- Wi-Fi: BBR is much higher than Reno/CUBIC; QUIC is lowest with aioquic.

### `throughput_median_log.png`

![Median throughput log scale](./results/plots/throughput_median_log.png)

The same median throughput data on a log scale. This makes low-throughput values
visible when BBR dominates the linear axis.

### `throughput_median_without_bbr.png`

![Median throughput without BBR](./results/plots/throughput_median_without_bbr.png)

Median throughput with BBR excluded. This is useful because BBR is so high in
Starlink and Wi-Fi that it compresses the Reno/CUBIC/QUIC differences in the
main chart.

### `throughput_runs_boxplot.png`

![Run-to-run throughput distribution](./results/plots/throughput_runs_boxplot.png)

Boxplot of individual run throughput values. Use this to see whether medians are
stable or whether one run is an outlier.

### `throughput_vs_latency.png`

![Throughput versus latency trade-off](./results/plots/throughput_vs_latency.png)

Scatter plot comparing throughput against latency p95. This is one of the best
summary graphs because it shows the speed-delay trade-off directly.

In the current bufferbloat results, Reno and CUBIC have high throughput but very
poor latency. BBR keeps similar throughput with much lower loaded latency.

## Recovery

### `recovery_time_median.png`

![Median recovery time](./results/plots/recovery_time_median.png)

Median time to return to at least 90 percent of pre-loss throughput after the
injected loss burst.

Lower is better. QUIC currently has no recovery value because the aioquic
fallback did not provide usable interval samples for this metric.

## Latency Under Load

### `latency_under_load_avg.png`

![Average latency under load](./results/plots/latency_under_load_avg.png)

Average ping RTT while the transfer is active. This gives the overall loaded
latency level.

### `latency_under_load_p95.png`

![P95 latency under load](./results/plots/latency_under_load_p95.png)

95th percentile ping RTT during active transfer. This is the main bufferbloat
graph because it captures sustained queueing delay.

Current result:

- Bufferbloat: Reno and CUBIC inflate RTT into seconds.
- Bufferbloat: BBR stays near low hundreds of milliseconds.
- Starlink: all algorithms show high RTT, as expected from the 600 ms path.
- Wi-Fi: loaded RTT remains low for Reno/CUBIC/QUIC, while BBR is higher but
  still far below bufferbloat Reno/CUBIC.

### `latency_under_load_p95_log.png`

![P95 latency under load log scale](./results/plots/latency_under_load_p95_log.png)

The same p95 loaded RTT data on a log scale. This keeps Wi-Fi, Starlink, and
multi-second bufferbloat values readable in one chart.

### `latency_under_load_max.png`

![Maximum latency under load](./results/plots/latency_under_load_max.png)

Maximum observed ping RTT during active transfer. Use this to discuss worst-case
latency spikes.

## TCP PCAP Metrics

### `tcp_retransmission_ratio.png`

![TCP retransmission ratio](./results/plots/tcp_retransmission_ratio.png)

Median TCP retransmissions divided by total TCP packets, extracted with tshark.

Only TCP algorithms appear here. QUIC is excluded because TCP retransmission
flags do not apply to UDP/QUIC packets.

Current result:

- Wi-Fi: Reno and CUBIC retransmit heavily because random loss is interpreted as
  congestion.
- Bufferbloat: Reno and CUBIC also show high retransmission pressure.
- BBR has much lower retransmission ratio in bufferbloat and Wi-Fi.

### `tcp_rtt_avg.png`

![Average TCP RTT from pcap](./results/plots/tcp_rtt_avg.png)

Average TCP ACK RTT from `tcp.analysis.ack_rtt` in the pcaps.

### `tcp_rtt_p95.png`

![P95 TCP RTT from pcap](./results/plots/tcp_rtt_p95.png)

95th percentile TCP ACK RTT from pcaps. This should broadly agree with the
ping-under-load story for TCP flows.

### `tcp_throughput_vs_retransmission.png`

![TCP throughput versus retransmission ratio](./results/plots/tcp_throughput_vs_retransmission.png)

Scatter plot connecting TCP throughput with retransmission ratio. It helps show
which algorithms keep throughput despite loss and which ones pay for throughput
with retransmissions.

## TCP CWND Summary

### `tcp_cwnd_avg.png`

![Average TCP CWND](./results/plots/tcp_cwnd_avg.png)

Average TCP congestion window in packets, computed from the sampled `ss` output.

### `tcp_cwnd_max.png`

![Maximum TCP CWND](./results/plots/tcp_cwnd_max.png)

Maximum observed TCP congestion window in packets.

### `tcp_cwnd_max_log.png`

![Maximum TCP CWND log scale](./results/plots/tcp_cwnd_max_log.png)

Maximum observed TCP congestion window on a log-like scale. This is useful when
one algorithm reaches much larger windows than the others.

## Wi-Fi CWND

### `cwnd_wifi.png`

![Wi-Fi CWND comparison](./results/plots/cwnd_wifi.png)

Stacked CWND panels for Reno, CUBIC, and BBR in the Wi-Fi scenario.

### `cwnd_wifi_log.png`

![Wi-Fi CWND comparison log scale](./results/plots/cwnd_wifi_log.png)

The same Wi-Fi CWND comparison with a log-like y-axis. Use this when BBR makes
the linear scale hard to read.

### `cwnd_wifi_reno_cubic.png`

![Wi-Fi Reno versus CUBIC CWND](./results/plots/cwnd_wifi_reno_cubic.png)

Focused Reno vs CUBIC comparison for Wi-Fi. This removes BBR so the two
loss-based algorithms are easier to compare.

### `cwnd_wifi_reno.png`

![Wi-Fi Reno CWND](./results/plots/cwnd_wifi_reno.png)

Reno-only CWND time series for Wi-Fi.

### `cwnd_wifi_cubic.png`

![Wi-Fi CUBIC CWND](./results/plots/cwnd_wifi_cubic.png)

CUBIC-only CWND time series for Wi-Fi.

### `cwnd_wifi_bbr.png`

![Wi-Fi BBR CWND](./results/plots/cwnd_wifi_bbr.png)

BBR-only CWND time series for Wi-Fi. BBR keeps a much larger effective sending
rate in this lossy scenario than Reno/CUBIC.

## Starlink CWND

### `cwnd_starlink.png`

![Starlink CWND comparison](./results/plots/cwnd_starlink.png)

Stacked CWND panels for Reno, CUBIC, and BBR in the Starlink-like scenario.

### `cwnd_starlink_log.png`

![Starlink CWND comparison log scale](./results/plots/cwnd_starlink_log.png)

The same Starlink CWND comparison with a log-like y-axis.

### `cwnd_starlink_reno_cubic.png`

![Starlink Reno versus CUBIC CWND](./results/plots/cwnd_starlink_reno_cubic.png)

Focused Reno vs CUBIC comparison for the high-RTT scenario.

### `cwnd_starlink_reno.png`

![Starlink Reno CWND](./results/plots/cwnd_starlink_reno.png)

Reno-only CWND time series for Starlink-like conditions.

### `cwnd_starlink_cubic.png`

![Starlink CUBIC CWND](./results/plots/cwnd_starlink_cubic.png)

CUBIC-only CWND time series for Starlink-like conditions.

### `cwnd_starlink_bbr.png`

![Starlink BBR CWND](./results/plots/cwnd_starlink_bbr.png)

BBR-only CWND time series for Starlink-like conditions. In the current run, BBR
achieves much higher throughput than Reno/CUBIC in this scenario, but it also
has higher TCP RTT p95.

## Bufferbloat CWND

### `cwnd_bufferbloat.png`

![Bufferbloat CWND comparison](./results/plots/cwnd_bufferbloat.png)

Stacked CWND panels for Reno, CUBIC, and BBR in the bufferbloat scenario.

### `cwnd_bufferbloat_log.png`

![Bufferbloat CWND comparison log scale](./results/plots/cwnd_bufferbloat_log.png)

The same bufferbloat CWND comparison with a log-like y-axis.

### `cwnd_bufferbloat_reno_cubic.png`

![Bufferbloat Reno versus CUBIC CWND](./results/plots/cwnd_bufferbloat_reno_cubic.png)

Focused Reno vs CUBIC comparison for bufferbloat. These algorithms build very
large queues in the deep-buffer setup.

### `cwnd_bufferbloat_reno.png`

![Bufferbloat Reno CWND](./results/plots/cwnd_bufferbloat_reno.png)

Reno-only CWND time series for bufferbloat.

### `cwnd_bufferbloat_cubic.png`

![Bufferbloat CUBIC CWND](./results/plots/cwnd_bufferbloat_cubic.png)

CUBIC-only CWND time series for bufferbloat.

### `cwnd_bufferbloat_bbr.png`

![Bufferbloat BBR CWND](./results/plots/cwnd_bufferbloat_bbr.png)

BBR-only CWND time series for bufferbloat. In the current run, BBR reaches near
line-rate throughput with far lower loaded RTT than Reno/CUBIC.
