# Every command this project supports. Run `make help` to list them.

.PHONY: help probe collect test

help:
	@echo "make probe     Call every Phase 0 source for Mount Washington and save raw responses"
	@echo "make collect   Save today's NWS and Open-Meteo forecasts for every location (needs NWS_CONTACT)"
	@echo "make test      Run the tests"

probe:
	bash scripts/phase0_probe.sh

collect:
	uv run python -m pipeline.collect_forecasts

test:
	uv run pytest -q
