# Every command this project supports. Run `make help` to list them.

.PHONY: help probe

help:
	@echo "make probe   Call every Phase 0 source for Mount Washington and save raw responses"

probe:
	bash scripts/phase0_probe.sh
