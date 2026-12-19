.PHONY: setup down validate test test-long test-short quick make-final pcap aggregate plots graphs report notebooks docs pptx clean

PCAP_JOBS ?= auto
PYTHON ?= $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)

setup:
	docker compose build
	docker compose up -d

down:
	docker compose down

validate:
	docker compose exec -e PYTHONPATH=/app mininet python3 mininet/validate_scenarios.py

test:
	docker compose exec -e PYTHONPATH=/app mininet python3 mininet/test_runner.py --duration 180 --runs 1 --loss-burst-second 60 --replace-existing-runs

test-long:
	docker compose exec -e PYTHONPATH=/app mininet python3 mininet/test_runner.py

test-short:
	docker compose exec -e PYTHONPATH=/app mininet python3 mininet/test_runner.py --duration 30 --disable-recovery-probe --runs 1

quick:
	docker compose exec -e PYTHONPATH=/app mininet python3 mininet/test_runner.py --duration 60 --runs 1 --loss-burst-second 20

make-final:
	$(MAKE) test
	$(MAKE) graphs
	docker compose exec -e PYTHONPATH=/app mininet python3 analysis/generate_report.py

aggregate:
	docker compose exec -e PYTHONPATH=/app mininet python3 analysis/aggregate_results.py

pcap:
	docker compose exec -e PYTHONPATH=/app mininet python3 analysis/analyze_pcap.py --jobs $(PCAP_JOBS)

report:
	docker compose exec -e PYTHONPATH=/app mininet python3 analysis/analyze_pcap.py --jobs $(PCAP_JOBS)
	docker compose exec -e PYTHONPATH=/app mininet python3 analysis/generate_report.py

plots:
	docker compose exec -e PYTHONPATH=/app mininet python3 analysis/aggregate_results.py
	docker compose exec -e PYTHONPATH=/app mininet python3 analysis/plot_results.py
	docker compose exec -e PYTHONPATH=/app mininet python3 analysis/plot_cwnd.py

graphs:
	docker compose exec -e PYTHONPATH=/app mininet python3 analysis/analyze_pcap.py --jobs $(PCAP_JOBS)
	docker compose exec -e PYTHONPATH=/app mininet python3 analysis/aggregate_results.py
	docker compose exec -e PYTHONPATH=/app mininet sh -lc 'python3 analysis/plot_results.py & python3 analysis/plot_cwnd.py & wait'

notebooks:
	docker compose up -d --build jupyter
	@docker compose exec jupyter jupyter server list

docs:
	@set -e; \
	cd docs; \
	if command -v latexmk >/dev/null 2>&1; then \
		latexmk -pdf -interaction=nonstopmode -halt-on-error samplepaper.tex; \
	else \
		pdflatex -interaction=nonstopmode -halt-on-error samplepaper.tex; \
		pdflatex -interaction=nonstopmode -halt-on-error samplepaper.tex; \
	fi

pptx:
	$(PYTHON) analysis/generate_presentation_pptx.py --input presentation.md --output presentation.pptx

clean:
	docker compose down --remove-orphans
	rm -rf results/raw results/plots results/validation results/payload
	rm -f results/summary_runs.csv results/summary_medians.csv results/pcap_summary.json results/report_summary.md
	mkdir -p results/raw results/plots results/validation results/payload
	@echo "Experiment artifacts removed. Re-run with: make setup && make test && make graphs && make report && make docs"
