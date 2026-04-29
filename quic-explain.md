# QUIC Explanation for This Project

## 1) What QUIC is

QUIC is a transport protocol that runs over UDP and provides:

- reliable delivery (like TCP)
- encryption by default (TLS 1.3 integrated)
- stream multiplexing (multiple streams in one connection)
- faster connection setup (can support 0-RTT in some cases)

In practice, QUIC is often used by HTTP/3, but your project uses QUIC directly as a transport benchmark against TCP Reno/CUBIC/BBR.

## 2) Why QUIC is tested inside Mininet hosts

Your methodology requires TCP and QUIC to share the same network path and the same traffic-control impairments.

That is why QUIC endpoints are launched through Mininet host namespaces (client and server), not through separate Docker services.

This keeps comparisons fair for:

- delay/jitter
- packet loss
- queue behavior (bufferbloat)

## 3) How your QUIC runner works

File: quic/quic_client.py
Class: QUICRunner

### Constructor

- binary_dir defaults to /app/quic/bin
- port defaults to 4433

Expected binaries:

- /app/quic/bin/quic-server
- /app/quic/bin/quic-client

### Executable check

Method _is_executable(host, path) runs:

- test -x <path>

If either binary is missing, the run is marked as skipped and a JSON file is written with status=skipped.

### Scenario output directory

Inside run_test:

- scenario_dir = Path("/app/results/raw") / scenario

This means each scenario (wifi, starlink, bufferbloat) gets its own folder, for example:

- /app/results/raw/wifi
- /app/results/raw/starlink

In that folder, QUIC output files are:

- quic.pcap
- quic.json

### QUIC server startup

The server side is started in the Mininet server host namespace:

- quic-server --bind 10.67.2.2:4433

Then it waits 1 second to allow startup.

### Packet capture

Router capture starts before client traffic:

- tcpdump -i any -w <scenario_dir>/quic.pcap udp port 4433

So all QUIC packets on the benchmark port are stored for later analysis.

### QUIC client run

Client command in Mininet client namespace:

- quic-client --connect 10.67.2.2:4433 --duration <duration> --json

Output is read as text.

### Cleanup and save

After client finishes:

- tcpdump is stopped
- quic-server is stopped
- output is parsed as JSON (if possible)
- result saved to <scenario_dir>/quic.json

If output is not valid JSON, raw output is still saved with a note.

## 4) What quic.json can contain

Case A: binaries missing

- status: skipped
- scenario: <name>
- reason: binary path info

Case B: valid JSON output

- whatever your QUIC client prints

Case C: non-JSON output

- status: ok
- scenario: <name>
- raw_output: full text
- note: output was not valid JSON

## 5) Important caveat for your report

QUIC congestion control depends on the implementation you run.

If your QUIC binary does not use the same CC algorithm as TCP CUBIC/BBR in a comparable way, state that clearly in methodology and conclusions.

A fair statement is:

- TCP and QUIC shared identical path impairments.
- Congestion-controller internals may differ by implementation.
- Therefore results compare protocol+implementation behavior, not a perfect algorithm-only isolate.

## 6) Quick troubleshooting checklist

If QUIC is always skipped:

1. Verify binaries exist in container:
   - docker compose exec mininet ls -l /app/quic/bin
2. Verify executable bit:
   - docker compose exec mininet test -x /app/quic/bin/quic-client && echo ok
3. Verify server can bind target IP in namespace:
   - check Mininet topology is up before QUIC run
4. Check logs:
   - /tmp/quic_server.log
   - /tmp/tcpdump_quic.log

## 7) Practical summary

Your QUIC integration is structurally correct for this assignment:

- same Mininet path as TCP
- per-scenario artifacts
- pcap capture
- graceful fallback when QUIC runtime is unavailable

The last step for strong results is ensuring your chosen QUIC binaries and their CC behavior are documented in the final report.
