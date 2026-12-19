# PDS TCP/QUIC Benchmark

Created for the PDS course at the Faculty of Information Technology, Brno
University of Technology (FIT BUT). The project uses Mininet to compare TCP
Reno, CUBIC, and BBR with QUIC under Wi-Fi-like loss, satellite-like delay and
jitter, and bufferbloat.

Run on Linux with Docker Compose and GNU Make. Mininet uses a privileged
container with host networking. The BBR tests require host kernel support
for TCP BBR and the `fq` queue discipline.

```sh
make setup
make test-short
make down
```

Use `make test` for the main experiment. It writes local run data to
`results/raw/`. While the container is running, use `make graphs` and
`make report` to regenerate the plots and Markdown summary. The repository
includes [example plots](results/plots/) and a
[benchmark summary](results/report_summary.md). Use `make docs` with LaTeX to
build the report PDF.
