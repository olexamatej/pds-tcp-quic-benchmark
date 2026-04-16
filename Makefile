.PHONY: setup down test dashboard clean

setup:
	docker compose build
	docker compose up -d

down:
	docker compose down

test:
	docker compose exec mininet python mininet/test_runner.py

dashboard:
	@echo "Open http://localhost:5000"
	@command -v xdg-open >/dev/null 2>&1 && xdg-open http://localhost:5000 || true

clean:
	docker compose down -v
	rm -rf results/*