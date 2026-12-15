# Market platform – common commands. `make help` lists them.
SHELL := /bin/bash
COMPOSE ?= $(shell docker compose version >/dev/null 2>&1 && echo "docker compose" || echo docker-compose)
SERVICES := auth orders inventory payments catalog chatbot
CORE := postgres mongo kafka kafka-init kafka-exporter $(SERVICES) gateway frontend otel-collector jaeger prometheus grafana
PY ?= python3
VENV := .venv
-include .env
export

.PHONY: help env up up-core down reset ps logs install-dev test test-unit test-int lint contracts \
        lake-batch lake-report time-travel backup explain dataset hooks

help: ## Show this help
	@grep -hE '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

env: ## Create .env from .env.example (then edit the values)
	@test -f .env && echo ".env already exists" || (cp .env.example .env && echo "created .env – change every value")

up: env ## Start the whole platform (databases, Kafka, Spark, lakehouse, services, gateway, UI, observability)
	$(COMPOSE) up -d --build

up-core: env ## Lighter start without Spark/lakehouse: services, gateway, UI, Kafka, generator, observability
	$(COMPOSE) up -d --build $(CORE) event-generator

down: ## Stop the platform (data volumes are kept)
	$(COMPOSE) down

reset: ## Stop the platform AND delete its data volumes (databases are re-seeded on next start)
	$(COMPOSE) down --volumes

ps: ## Containers and health
	$(COMPOSE) ps

logs: ## Follow logs (make logs s=orders)
	$(COMPOSE) logs -f --tail=100 $(s)

install-dev: ## Local virtualenv with the test dependencies of every service
	$(PY) -m venv $(VENV)
	for s in $(SERVICES); do $(VENV)/bin/pip install -q -r services/$$s/requirements-dev.txt; done
	$(VENV)/bin/pip install -q -r tests/requirements.txt kafka-python-ng==2.2.3

test-unit: ## Unit + contract tests of every service (no Docker needed)
	@set -e; for s in $(SERVICES); do echo "== $$s"; (cd services/$$s && ../../$(VENV)/bin/python -m pytest -q); done
	$(VENV)/bin/python -m pytest -q streaming/tests

test-int: ## Integration + e2e tests through the gateway (stack must be up)
	cd tests && ../$(VENV)/bin/python -m pytest -v

test: test-unit test-int ## All tests

lint: ## Ruff on the services, tests and contract tooling
	$(VENV)/bin/ruff check services tests scripts/export_contracts.py streaming/tests

contracts: ## Regenerate the OpenAPI / GraphQL contracts from the code
	$(VENV)/bin/python scripts/export_contracts.py

lake-batch: ## Lakehouse batch chain: ingest -> staging -> curated -> consumption
	$(COMPOSE) --profile batch run --rm lakehouse-batch

lake-report: ## Copy the latest data-quality report from MinIO to docs/reports/
	$(COMPOSE) run --rm --entrypoint /bin/sh minio-init -c '\
	  mc alias set local http://minio:9000 "$$MINIO_ROOT_USER" "$$MINIO_ROOT_PASSWORD" >/dev/null && \
	  f=$$(mc find local/curated/_quality_reports --name "part-*" | sort | tail -1) && mc cat "$$f"' \
	  > docs/reports/quality_report.json && cat docs/reports/quality_report.json

time-travel: ## Delta Lake time-travel demo on curated/inventory_stock
	$(COMPOSE) --profile batch run --rm --entrypoint /bin/bash lakehouse-batch -c '\
	  cd /app && /opt/spark/bin/spark-submit --master "local[2]" --conf spark.jars.ivy=/tmp/ivy \
	  --packages io.delta:delta-spark_2.12:3.2.0,org.apache.hadoop:hadoop-aws:3.3.4 demo_time_travel.py'

backup: ## PostgreSQL dump + restore test (row counts compared)
	COMPOSE="$(COMPOSE)" bash db/postgres/backup/backup_restore.sh

explain: ## EXPLAIN before/after an index + partition pruning demo
	$(COMPOSE) exec -T postgres psql -U $(POSTGRES_ADMIN_USER) -d $(POSTGRES_DB) < db/postgres/explain/explain_demo.sql

dataset: ## Rebuild data/sample from the UCI Online Retail II dataset
	$(PY) scripts/prepare_dataset.py

hooks: ## Use the repository git hooks
	git config core.hooksPath scripts/git-hooks
