# PDS Transport Protocol Comparison

Runs TCP (Reno, CUBIC, BBR) and QUIC benchmarks in Mininet and generates plots
and a PDF report.

Scenarios include WiFi, Starlink-like latency/jitter, and bufferbloat. Raw data,
pcaps, plots, and the generated report are stored in the repository.

## Requirements

- Linux host
- Docker with `docker compose`

## Run

Build and start the environment:

```bash
make setup
```

Run the main benchmark:

```bash
make test
```

This runs the default experiment set and stores outputs under `results/`.

Generate plots and summaries:

```bash
make graphs
make report
```

`make graphs` processes pcaps and creates the figures in `results/plots/`.
`make report` generates `results/report_summary.md`.

Build the PDF report:

```bash
make docs
```

Create the submission archive:

```bash
make make_zip
```

## Useful shortcuts

```bash
make test-short   # quick smoke test
make quick        # shorter benchmark run
make validate     # check scenario emulation
make clean        # remove generated artifacts
```

## Outputs

- `results/raw/` - raw run data and pcaps
- `results/plots/` - generated figures
- `results/report_summary.md` - markdown summary
- `docs/samplepaper.pdf` - final PDF
