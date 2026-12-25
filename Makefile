SHELL := /bin/bash
.PHONY: check rtl lint synthesis proof formal
check: lint synthesis rtl vectors

lint:
	verilator --lint-only -Wall -Wno-DECLFILENAME -Wno-UNUSEDSIGNAL --top-module tt_um_unlighter_rivet src/*.v

synthesis:
	mkdir -p build
	yosys -ql build/synth.log -p 'read_verilog src/*.v; synth -top tt_um_unlighter_rivet; check -assert; stat'
	tail -35 build/synth.log

rtl:
	$(MAKE) -C test
	python3 -m cocotb_tools.check_results test/results.xml

.PHONY: vectors
vectors:
	mkdir -p build
	PYTHONPATH=tools python3 test/vectors.py
	iverilog -g2012 -s lane_tb -o build/lane test/lane_tb.v src/lane.v
	vvp build/lane

proof:
	lean -DwarningAsError=true formal/Contracts.lean

formal:
	sby -f -d build/formal formal/lane.sby
