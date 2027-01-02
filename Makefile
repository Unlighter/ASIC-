# Run the same four-station program and peripheral tests as Tiny Tapeout.
.DEFAULT_GOAL := test
.PHONY: test archive map figures
test: check pins
archive:
	python3 signum/v2/release.py
map:
	python3 tools/map/build.py --check
figures:
	python3 test/figures.py

include signum/v2/Makefile

.PHONY: bench bench-gates
bench:
	python3 bench/draw.py
	python3 bench/trial.py
	python3 bench/waveforms.py
	python3 bench/lockstep.py
	python3 bench/margin.py
	python3 bench/modbus.py
	python3 bench/gallery.py

bench-gates:
	python3 bench/trial.py --gates
	python3 bench/margin.py --gates
	python3 bench/modbus.py --gates
	python3 bench/power.py

.PHONY: coverage
coverage:
	python3 bench/lockstep.py --coverage

.PHONY: site
site:
	python3 bench/trial.py
	python3 tools/layout.py
	python3 test/layout_check.py
	python3 tools/layout.py --portrait
	python3 test/layout_check.py --portrait
	python3 tools/layout.py --clean65
	python3 test/layout_check.py --clean65
	python3 tools/layout.py --plain65
	python3 test/layout_check.py --plain65
	python3 site/cells.py --check
	python3 site/build.py
	python3 site/check.py

.PHONY: delay
delay:
	python3 bench/timing.py

.PHONY: portrait
portrait:
	python3 tools/portrait.py
	python3 bench/timing.py --portrait

.PHONY: release65
release65: figures map
	python3 bench/plain65.py --strict
	python3 bench/test_plain65.py
	python3 tools/layout.py --plain65
	python3 test/layout_check.py --plain65
	python3 tools/placement.py --check
	python3 tools/release65.py
