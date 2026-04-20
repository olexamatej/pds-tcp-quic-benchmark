# Graph Explanation

This file explains every graph currently generated under `results/plots`.

The current data comes from the run-id layout:

```text
results/raw/<scenario>/<algorithm>/run_<n>/
```

Legacy flat artifacts such as `results/raw/wifi/cubic.json` are ignored unless
an analysis command is explicitly run with `--include-legacy`.

Current run set:

- Scenarios: `wifi`, `starlink`, `bufferbloat`
- Algorithms: `reno`, `cubic`, `bbr`, `quic`
- Runs per scenario/algorithm: 3
- TCP traffic source: `iperf3`
- QUIC traffic source: aioquic fallback
- TCP pcap analysis: `tshark`
- Loaded latency: parallel `ping`
- TCP CWND: sampled from `ss`

Important QUIC caveat:

- QUIC rows are `partial_ok` in this result set. The aioquic server measured
  received bytes and throughput, but the client did not always produce complete
  JSON in the older run.
- QUIC therefore has usable throughput/goodput and loaded-ping latency, but no
  TCP RTT, TCP retransmission, TCP CWND, or recovery-time bars in these graphs.
- aioquic's congestion-control behavior is not a like-for-like Reno/CUBIC/BBR
  kernel TCP comparison. Document it as a QUIC-stack fallback measurement.

## Metric Coverage

| Section | Metric | Current status | How it is measured | Caveat |
|---|---|---|---|---|
| 20.1 | Throughput | Yes | Receiver-side Mbps from `iperf3` for TCP and server-side Mbps from aioquic for QUIC | This is application receiver throughput, so it is very close to goodput in this setup |
| 20.2 | Goodput | Yes | `goodput_mbps` from receiver bytes; `goodput_ratio` from received bytes / sent bytes where both sides are available | QUIC goodput ratio is missing in the old `partial_ok` rows because client sent-byte JSON was incomplete |
| 20.3 | RTT / latency | Yes | Loaded RTT from parallel ping; TCP ACK RTT from `tcp.analysis.ack_rtt` in pcaps | QUIC encrypted UDP traffic does not expose TCP ACK RTT |
| 20.4 | Packet loss | Partial | TCP retransmission ratio from pcap plus ICMP ping loss during transfer | This is not exact link-layer packet loss; QUIC loss is not decoded |
| 20.5 | Jitter | Yes | Standard deviation of loaded ping RTT and standard deviation of TCP ACK RTT | Standard deviation is a practical jitter proxy, not RFC RTP inter-arrival jitter |
| 20.6 | Recovery time | Partial | Time after the induced loss burst until interval throughput returns to 90 percent of pre-burst baseline | Works for TCP iperf interval data; absent for current QUIC partial rows |
| 20.7 | Fairness | No | Not currently measured | Needs simultaneous multi-flow tests and Jain's fairness index |

Short answer: the implementation now measures throughput, goodput, latency,
packet-loss proxies, jitter, and TCP recovery well enough for the report. It
does not yet measure fairness correctly. Do not claim fairness results unless a
multi-flow fairness experiment is added.

## Reasoned Plan Check

| Plan item | Status | Notes |
|---|---|---|
| Reproducible topology with documented parameters | Done | Mininet topology plus scripted `tc netem` scenarios |
| Throughput, latency, packet loss measured together | Mostly done | Throughput/goodput, ping latency, ping loss, and TCP retransmission ratio are recorded together |
| Compare CUBIC, another TCP CC, and QUIC in all scenarios | Done | Current set compares Reno, CUBIC, BBR, and aioquic QUIC |
| Use medians over repeated runs | Done, but with 3 runs | The plan recommended at least 5 runs; current `test-final` uses 3 |
| Recovery after induced packet loss | Partial | TCP recovery is measured automatically; QUIC recovery is missing in current partial rows |
| Wireshark/pcap analysis | Partial | pcaps are captured and tshark extracts TCP RTT/retransmits; QUIC internals remain mostly encrypted |
| Ping-under-load bufferbloat graph | Done | The latency-under-load graphs are the strongest bufferbloat evidence |
| AQM experiment, pfifo vs fq_codel | Not done | This would be a useful extension, but it is not in the current graph set |
| RTT unfairness / Jain fairness | Not done | Needs at least two concurrent flows with different RTTs |
| QUIC slow-start or handshake timing comparison | Partial | aioquic records handshake time, but no graph currently explains QUIC slow-start timing |

## Throughput And Goodput

### `throughput_median.png`

![Median throughput by scenario](./results/plots/throughput_median.png)

Median receiver-side throughput in Mbps for each scenario and algorithm. Higher
is better only when latency is also acceptable.

Current result:

- Bufferbloat: Reno, CUBIC, and BBR all reach about 9 Mbps, so throughput alone
  hides the problem.
- Starlink: BBR is far higher than Reno/CUBIC/QUIC in this run.
- Wi-Fi: BBR is far higher than Reno/CUBIC under random loss.
- QUIC/aioquic is low in all scenarios.

Most important caveat: this graph must be read together with
`latency_under_load_p95.png`. In bufferbloat, Reno and CUBIC look good here but
produce multi-second queueing delay.

### `throughput_median_log.png`

![Median throughput log scale](./results/plots/throughput_median_log.png)

The same median throughput values on a log y-axis. This makes low-throughput
QUIC and Starlink Reno/CUBIC visible even when BBR dominates the linear chart.

Use this graph when the normal throughput chart visually flattens the smaller
bars.

### `throughput_median_without_bbr.png`

![Median throughput without BBR](./results/plots/throughput_median_without_bbr.png)

Median throughput with BBR removed. This lets Reno, CUBIC, and QUIC differences
stay readable in Wi-Fi and Starlink, where BBR otherwise dominates the y-axis.

Important result:

- In Wi-Fi, Reno and CUBIC are close to each other and much faster than aioquic.
- In Starlink, both Reno and CUBIC are very low compared with the link rate.

### `goodput_median.png`

![Median goodput by scenario](./results/plots/goodput_median.png)

Median application goodput in Mbps. For TCP, this comes from `iperf3`
`end.sum_received`. For QUIC, it comes from aioquic server-side received bytes.

In this project, `throughput_mbps` is also receiver-side, so the goodput graph
is intentionally similar to the throughput graph. The graph exists so the report
can explicitly answer the goodput requirement instead of leaving it implicit.

### `goodput_ratio.png`

![Delivered-to-sent goodput ratio](./results/plots/goodput_ratio.png)

Ratio of received application bytes to sent application bytes. A value near 1
means nearly all application bytes sent by the traffic generator were delivered.

Current result:

- TCP ratios are near 1 in most cases because TCP eventually delivers data even
  when it retransmits heavily.
- Starlink Reno and CUBIC have lower ratios in the current run, which reflects
  runs where the sender pushed bytes that were not all counted as received by
  the end of the measurement window.
- QUIC ratios are blank in this old run because the aioquic client-side byte
  JSON was incomplete. Future runs with `client_result.json` should fill this.

Important caveat: goodput ratio is not the same as retransmission ratio. TCP can
have a goodput ratio near 1 and still waste many packets on retransmissions.

### `throughput_runs_boxplot.png`

![Run-to-run throughput distribution](./results/plots/throughput_runs_boxplot.png)

Boxplot of individual run throughput values, grouped by scenario and algorithm.

Use this to check whether a median is stable or whether one run is doing too
much work. With only 3 runs per cell, this is a sanity check, not a strong
statistical claim.

### `throughput_vs_latency.png`

![Throughput versus latency trade-off](./results/plots/throughput_vs_latency.png)

Scatter plot of median throughput against p95 loaded RTT. Both axes use a log
scale so Wi-Fi, Starlink, and bufferbloat can fit in one plot.

This is the best summary graph for the report:

- Good points are toward the upper-left: high throughput, low latency.
- Bad bufferbloat points move far right: throughput stays high, but delay
  explodes.
- BBR in bufferbloat is the interesting contrast: similar throughput to
  Reno/CUBIC, much lower loaded latency.

## Recovery

### `recovery_time_median.png`

![Median recovery time](./results/plots/recovery_time_median.png)

Median time to recover after the induced loss burst. The runner injects a short
100 percent loss burst, then uses 0.5 s throughput intervals to find when the
flow returns to at least 90 percent of its pre-burst baseline.

Lower is better.

Current result:

- TCP has recovery values.
- QUIC is blank because the current aioquic partial rows do not have usable
  interval samples.

Important caveat: this is throughput recovery, not raw CWND recovery. It is a
good report metric because it is user-visible, but for TCP internals you should
also discuss the CWND graphs.

## Latency, Packet Loss, And Jitter

### `latency_under_load_avg.png`

![Average latency under load](./results/plots/latency_under_load_avg.png)

Average ping RTT while the transfer is active. This measures user-visible
latency during load.

Use it as a general latency level, but prefer the p95 graph for the main
bufferbloat argument because averages can hide tail delay.

### `latency_under_load_p95.png`

![P95 latency under load](./results/plots/latency_under_load_p95.png)

95th percentile ping RTT while the transfer is active. This is the main
bufferbloat graph.

Current result:

- Bufferbloat Reno and CUBIC inflate loaded RTT into seconds.
- Bufferbloat BBR stays around low hundreds of milliseconds.
- Starlink is high for everyone because the path itself is about 600 ms RTT.
- Wi-Fi stays low compared with bufferbloat.

This graph is more important than raw throughput for the bufferbloat scenario.

### `latency_under_load_p95_log.png`

![P95 latency under load log scale](./results/plots/latency_under_load_p95_log.png)

The same p95 loaded RTT values on a log y-axis. This keeps Wi-Fi, Starlink, and
multi-second bufferbloat values readable in one chart.

Use this if the normal p95 plot makes Wi-Fi differences impossible to see.

### `latency_under_load_max.png`

![Maximum latency under load](./results/plots/latency_under_load_max.png)

Maximum observed ping RTT during active transfer. This shows worst-case latency
spikes.

Use it carefully: one maximum sample can be noisy. It is useful as supporting
evidence after the p95 graph, not as the only latency claim.

### `loaded_rtt_jitter_std.png`

![Loaded RTT jitter from ping](./results/plots/loaded_rtt_jitter_std.png)

Standard deviation of ping RTT while the transfer is active. This is the
project's loaded-jitter graph.

Current result:

- Bufferbloat Reno and CUBIC have very high jitter because queue delay swings by
  seconds.
- Starlink has meaningful jitter by design because the scenario uses
  `delay 300ms 75ms`.
- Wi-Fi has low absolute jitter compared with bufferbloat.

Important caveat: this is RTT standard deviation, a practical jitter proxy. It
is not RTP inter-arrival jitter.

### `ping_loss_ratio.png`

![ICMP loss during transfer](./results/plots/ping_loss_ratio.png)

Estimated ICMP ping loss ratio during the transfer. It is derived from missing
ping sequence numbers between the first and last received reply.

Use it as a packet-loss sanity check under load:

- Wi-Fi should show loss because the scenario injects 4 percent random loss.
- Starlink should show loss because the scenario injects 1 percent loss.
- Bufferbloat can show ICMP loss when queues fill and probes are dropped.

Important caveat: this is ICMP probe loss, not exact TCP or QUIC data-packet
loss.

## TCP PCAP Metrics

### `tcp_retransmission_ratio.png`

![TCP retransmission ratio](./results/plots/tcp_retransmission_ratio.png)

Median TCP retransmissions divided by total TCP packets, extracted from pcaps
with `tshark`.

Only Reno, CUBIC, and BBR appear here. QUIC is UDP and encrypted, so TCP
retransmission flags do not apply.

Current result:

- Wi-Fi Reno and CUBIC retransmit heavily because random loss is interpreted as
  congestion.
- Bufferbloat Reno and CUBIC also show high retransmission pressure.
- BBR has much lower retransmission ratio in Wi-Fi and bufferbloat.

This is the best TCP packet-loss proxy in the current graph set.

### `tcp_rtt_avg.png`

![Average TCP RTT from pcap](./results/plots/tcp_rtt_avg.png)

Average TCP ACK RTT from `tcp.analysis.ack_rtt` in the pcaps.

Use it to connect packet-level TCP behavior to the loaded ping graphs. It is
TCP-only, so QUIC is absent.

### `tcp_rtt_p95.png`

![P95 TCP RTT from pcap](./results/plots/tcp_rtt_p95.png)

95th percentile TCP ACK RTT from pcaps.

This should broadly agree with the loaded-ping story for TCP flows:

- Bufferbloat Reno/CUBIC show very high p95 RTT.
- BBR keeps bufferbloat TCP RTT much lower.
- Starlink has high RTT because of the scenario delay.

### `tcp_rtt_jitter_std.png`

![TCP RTT jitter from pcap](./results/plots/tcp_rtt_jitter_std.png)

Standard deviation of TCP ACK RTT from pcap analysis. This is TCP-only jitter
from the transport trace.

Use this with `loaded_rtt_jitter_std.png`:

- Ping jitter is user-visible RTT variation.
- TCP RTT jitter is protocol-level RTT variation observed in TCP ACK timing.

### `tcp_throughput_vs_retransmission.png`

![TCP throughput versus retransmission ratio](./results/plots/tcp_throughput_vs_retransmission.png)

Scatter plot connecting TCP throughput with TCP retransmission ratio.

This graph helps separate two behaviors:

- High throughput with low retransmissions: efficient use of the link.
- High throughput with high retransmissions: link is busy, but waste and loss
  pressure are high.

It is TCP-only. Use the marker shape to distinguish scenarios and color to
distinguish algorithms.

## TCP CWND Summary

### `tcp_cwnd_avg.png`

![Average TCP CWND](./results/plots/tcp_cwnd_avg.png)

Average TCP congestion window in packets, computed from sampled `ss` output.

Use it as a coarse summary of how much in-flight data each TCP algorithm tends
to maintain.

### `tcp_cwnd_max.png`

![Maximum TCP CWND](./results/plots/tcp_cwnd_max.png)

Maximum observed TCP congestion window in packets.

This highlights aggressive window growth:

- Reno and CUBIC reach very large CWND in bufferbloat.
- BBR does not need a huge CWND in bufferbloat to reach similar throughput.
- In Starlink, BBR reaches a large CWND to fill the high-BDP path.

### `tcp_cwnd_max_log.png`

![Maximum TCP CWND log scale](./results/plots/tcp_cwnd_max_log.png)

Maximum observed TCP CWND on a log-like scale. Use this when the normal CWND
max plot compresses smaller values.

## Per-Run CWND

The multi-run CWND overview plots are useful for checking repeatability, but
they are visually dense. The per-run CWND plots below are better for the final
report because each panel contains one run only.

Use these as the main CWND evidence:

- `cwnd_bufferbloat_run_3.png`
- `cwnd_starlink_run_1.png`
- `cwnd_wifi_run_3.png`

Those three are representative of the current medians. If the experiments are
rerun, the representative run choice should be recalculated.

### `cwnd_bufferbloat_run_1.png`

![Bufferbloat CWND run 1](./results/plots/cwnd_bufferbloat_run_1.png)

Single-run bufferbloat CWND comparison. Reno, CUBIC, and BBR are separated into
their own panels with independent y-axes, so the mechanism is much easier to
read than in the multi-run overview.

### `cwnd_bufferbloat_run_2.png`

![Bufferbloat CWND run 2](./results/plots/cwnd_bufferbloat_run_2.png)

Single-run bufferbloat CWND comparison. This run clearly shows Reno and CUBIC
holding very large congestion windows while BBR uses a much smaller window.

### `cwnd_bufferbloat_run_3.png`

![Bufferbloat CWND run 3](./results/plots/cwnd_bufferbloat_run_3.png)

Single-run bufferbloat CWND comparison. This is the recommended bufferbloat
CWND figure for the report because it is closest to the current median behavior.

### `cwnd_starlink_run_1.png`

![Starlink CWND run 1](./results/plots/cwnd_starlink_run_1.png)

Single-run Starlink-like CWND comparison. This is the recommended Starlink CWND
figure for the report because it is closest to the current median behavior.

### `cwnd_starlink_run_2.png`

![Starlink CWND run 2](./results/plots/cwnd_starlink_run_2.png)

Single-run Starlink-like CWND comparison. Use it as supporting material if you
want to show run-to-run variation on the high-RTT path.

### `cwnd_starlink_run_3.png`

![Starlink CWND run 3](./results/plots/cwnd_starlink_run_3.png)

Single-run Starlink-like CWND comparison. Use it as supporting material or in
the appendix if the report discusses repeatability.

### `cwnd_wifi_run_1.png`

![Wi-Fi CWND run 1](./results/plots/cwnd_wifi_run_1.png)

Single-run Wi-Fi CWND comparison. This run is less representative than run 3 in
the current data, but it is useful as repeatability evidence.

### `cwnd_wifi_run_2.png`

![Wi-Fi CWND run 2](./results/plots/cwnd_wifi_run_2.png)

Single-run Wi-Fi CWND comparison. This run is readable and shows the main Wi-Fi
pattern: Reno/CUBIC windows stay small while BBR operates at a larger window.

### `cwnd_wifi_run_3.png`

![Wi-Fi CWND run 3](./results/plots/cwnd_wifi_run_3.png)

Single-run Wi-Fi CWND comparison. This is the recommended Wi-Fi CWND figure for
the report because it is closest to the current median behavior.

## Wi-Fi CWND

### `cwnd_wifi.png`

![Wi-Fi CWND comparison](./results/plots/cwnd_wifi.png)

Stacked CWND time-series panels for Reno, CUBIC, and BBR in the Wi-Fi scenario.
Each line is one run, resampled into 0.5 s bins.

Current result: Reno and CUBIC keep small windows under random loss, while BBR
keeps a much stronger sending window and gets higher throughput.

### `cwnd_wifi_log.png`

![Wi-Fi CWND comparison log scale](./results/plots/cwnd_wifi_log.png)

The same Wi-Fi CWND comparison with a log-like y-axis.

Use it when BBR makes the Reno/CUBIC window movement hard to read on a linear
axis.

### `cwnd_wifi_reno_cubic.png`

![Wi-Fi Reno versus CUBIC CWND](./results/plots/cwnd_wifi_reno_cubic.png)

Focused Reno vs CUBIC CWND comparison for Wi-Fi.

This removes BBR so the two loss-based TCP algorithms are readable on the same
visual scale.

### `cwnd_wifi_reno.png`

![Wi-Fi Reno CWND](./results/plots/cwnd_wifi_reno.png)

Reno-only CWND time series for Wi-Fi.

Use this when discussing Reno's repeated reductions under random wireless loss.

### `cwnd_wifi_cubic.png`

![Wi-Fi CUBIC CWND](./results/plots/cwnd_wifi_cubic.png)

CUBIC-only CWND time series for Wi-Fi.

Use this to show that CUBIC is also loss-sensitive in this scenario, even though
its growth function differs from Reno.

### `cwnd_wifi_bbr.png`

![Wi-Fi BBR CWND](./results/plots/cwnd_wifi_bbr.png)

BBR-only CWND time series for Wi-Fi.

Current result: BBR keeps much higher throughput than Reno/CUBIC under random
loss, but its loaded RTT is also higher than Reno/CUBIC in Wi-Fi.

## Starlink CWND

### `cwnd_starlink.png`

![Starlink CWND comparison](./results/plots/cwnd_starlink.png)

Stacked CWND time-series panels for Reno, CUBIC, and BBR in the Starlink-like
scenario.

Current result: BBR opens the window enough to use the high-BDP path; Reno and
CUBIC stay much lower and achieve poor throughput.

### `cwnd_starlink_log.png`

![Starlink CWND comparison log scale](./results/plots/cwnd_starlink_log.png)

The same Starlink CWND comparison with a log-like y-axis.

Use it to read Reno/CUBIC behavior even when BBR's larger window dominates the
linear scale.

### `cwnd_starlink_reno_cubic.png`

![Starlink Reno versus CUBIC CWND](./results/plots/cwnd_starlink_reno_cubic.png)

Focused Reno vs CUBIC comparison for the high-RTT scenario.

This is useful for explaining why loss-based algorithms struggle to fill a
long-delay path when random loss is also present.

### `cwnd_starlink_reno.png`

![Starlink Reno CWND](./results/plots/cwnd_starlink_reno.png)

Reno-only CWND time series for Starlink-like conditions.

Use this to discuss slow growth and reduction cycles on a high-RTT path.

### `cwnd_starlink_cubic.png`

![Starlink CUBIC CWND](./results/plots/cwnd_starlink_cubic.png)

CUBIC-only CWND time series for Starlink-like conditions.

Use it to compare against Reno and show that CUBIC still does not reach BBR-like
throughput here.

### `cwnd_starlink_bbr.png`

![Starlink BBR CWND](./results/plots/cwnd_starlink_bbr.png)

BBR-only CWND time series for Starlink-like conditions.

Current result: BBR achieves much higher throughput than Reno/CUBIC, but the
TCP RTT p95 graph shows it can also produce higher TCP RTT in this scenario.

## Bufferbloat CWND

### `cwnd_bufferbloat.png`

![Bufferbloat CWND comparison](./results/plots/cwnd_bufferbloat.png)

Stacked CWND time-series panels for Reno, CUBIC, and BBR in the bufferbloat
scenario.

This is the CWND counterpart to the latency-under-load graphs: Reno and CUBIC
build very large windows and deep queues.

### `cwnd_bufferbloat_log.png`

![Bufferbloat CWND comparison log scale](./results/plots/cwnd_bufferbloat_log.png)

The same bufferbloat CWND comparison with a log-like y-axis.

Use it to compare algorithms even when Reno/CUBIC windows are much larger than
BBR's.

### `cwnd_bufferbloat_reno_cubic.png`

![Bufferbloat Reno versus CUBIC CWND](./results/plots/cwnd_bufferbloat_reno_cubic.png)

Focused Reno vs CUBIC comparison for bufferbloat.

Both algorithms build large queues in the deep-buffer setup. This explains why
their throughput looks good while loaded latency is terrible.

### `cwnd_bufferbloat_reno.png`

![Bufferbloat Reno CWND](./results/plots/cwnd_bufferbloat_reno.png)

Reno-only CWND time series for bufferbloat.

Use this to show Reno's large in-flight data and repeated reactions to loss in a
deep queue.

### `cwnd_bufferbloat_cubic.png`

![Bufferbloat CUBIC CWND](./results/plots/cwnd_bufferbloat_cubic.png)

CUBIC-only CWND time series for bufferbloat.

Use this to show that CUBIC reaches line-rate throughput by filling the queue,
which is exactly the bufferbloat trap.

### `cwnd_bufferbloat_bbr.png`

![Bufferbloat BBR CWND](./results/plots/cwnd_bufferbloat_bbr.png)

BBR-only CWND time series for bufferbloat.

Current result: BBR reaches near line-rate throughput with far lower loaded RTT
than Reno/CUBIC, so it is the strongest contrast in the bufferbloat scenario.
