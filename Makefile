# Run the same four-station program and peripheral tests as Tiny Tapeout.
.DEFAULT_GOAL := test
.PHONY: test archive map
test: check pins
archive:
	python3 weave/v2/release.py --rebuild
map:
	python3 tools/map/build.py --check

include weave/v2/Makefile
