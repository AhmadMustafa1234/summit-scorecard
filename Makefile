# Every command this project supports. Run `make help` to list them.

.PHONY: help probe collect observations test

help:
	@echo "make probe     Call every Phase 0 source for Mount Washington and save raw responses"
	@echo "make collect   Save today's NWS and Open-Meteo forecasts for every location (needs NWS_CONTACT)"
	@echo "make observations  Save finished days of summit observations from the last 7 days"
	@echo "make test      Run the tests"

probe:
	bash scripts/phase0_probe.sh

collect:
	uv run python -m pipeline.collect_forecasts

observations:
	uv run python -m pipeline.collect_observations

test:
	uv run pytest -q
