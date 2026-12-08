.DEFAULT_GOAL := help
UV ?= uv

.PHONY: help setup run run-offline test lint format docs dashboard site site-build demo-gaps docker-run clean

help: ## Show available targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

setup: ## Install the locked environment (Python 3.12 is fetched by uv if missing)
	$(UV) sync --frozen

run: setup ## Run the full pipeline against the live World Bank API
	$(UV) run wbp run

run-offline: setup ## Run the full pipeline from recorded API responses (no network)
	$(UV) run wbp run --replay tests/fixtures/api

test: setup ## Unit + end-to-end tests (offline) and lint
	$(UV) run pytest
	$(MAKE) lint

lint: ## Ruff + mypy
	$(UV) run ruff check src tests scripts
	$(UV) run ruff format --check src tests scripts
	$(UV) run mypy src

format: ## Auto-format
	$(UV) run ruff check --fix src tests scripts
	$(UV) run ruff format src tests scripts

docs: setup ## Generate and serve dbt docs (lineage graph, column docs) on :8080
	WBP_WAREHOUSE_PATH=$(CURDIR)/data/warehouse.duckdb $(UV) run dbt docs generate --project-dir dbt --profiles-dir dbt
	WBP_WAREHOUSE_PATH=$(CURDIR)/data/warehouse.duckdb $(UV) run dbt docs serve --project-dir dbt --profiles-dir dbt --port 8080

dashboard: ## Streamlit dashboard over the marts (run `make run` first)
	$(UV) sync --frozen --extra dashboard
	$(UV) run streamlit run dashboard/app.py

site: ## Interactive site (Observable Framework) on :3000, from the local warehouse (run `make run` first)
	cd site && npm ci && npm run dev

site-build: ## Build the static site into site/dist (run `make run` first)
	cd site && npm ci && npm run build

demo-gaps: setup ## Show missing-data handling: replay fixtures with injected gaps
	$(UV) run python scripts/make_gap_fixtures.py data/demo_gaps/api
	$(UV) run wbp run --config config/demo_gaps.yaml --replay data/demo_gaps/api

docker-run: ## Run the full pipeline in Docker (outputs land in ./data and ./reports)
	docker compose run --rm pipeline

clean: ## Remove local data and build artefacts
	rm -rf data/raw data/demo_gaps data/warehouse.duckdb dbt/target dbt/logs logs .pytest_cache
