# Every command this project supports. Run `make help` to list them.

.PHONY: help probe collect observations synoptic backfill build site test

help:
	@echo "make probe     Call every Phase 0 source for Mount Washington and save raw responses"
	@echo "make collect   Save today's NWS and Open-Meteo forecasts for every location (needs NWS_CONTACT)"
	@echo "make observations  Save finished days of summit observations from the last 7 days"
	@echo "make synoptic  Save finished days of Cascades station observations from Synoptic (needs SYNOPTIC_TOKEN; not committed)"
	@echo "make backfill  Save past Open-Meteo forecasts (previous runs and historical) for finished months since 2024-01"
	@echo "make build     Rebuild data/warehouse.duckdb from raw files and run the SQL data tests"
	@echo "make site      Build the results page into site/index.html (run make build first)"
	@echo "make test      Run the tests"

probe:
	bash scripts/phase0_probe.sh

collect:
	uv run python -m pipeline.collect_forecasts

observations:
	uv run python -m pipeline.collect_observations

synoptic:
	uv run python -m pipeline.collect_synoptic

backfill:
	uv run python -m pipeline.backfill_open_meteo previous_runs 2024-01
	uv run python -m pipeline.backfill_open_meteo historical 2024-01

build:
	uv run python -m pipeline.build_warehouse

site:
	uv run python -m pipeline.build_site

test:
	uv run pytest -q
