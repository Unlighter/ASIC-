# Invoke from the repository root with make -f weave/Makefile.
.PHONY: prepare pins ihp proof fpga
prepare:
	python3 weave/build.py

ihp: prepare
	mkdir -p build/reach
	python3 reach/pdk.py
	cp build/reach/RM_*.v build/weave/
	$(MAKE) -f weave/Makefile pins MODEL=ihp

MODEL ?= inferred
DIR := $(CURDIR)/build/weave
SIMDIR := sim_build/weave-$(MODEL)
ifeq ($(MODEL),ihp)
MODELS := RM_IHPSG13_1P_core_behavioral_bm_bist.v RM_IHPSG13_1P_256x32_c2_bm_bist.v
FLAGS := -DREACH_IHP -DFUNCTIONAL
endif
pins: prepare
	PYTHONPATH=$(CURDIR)/weave:$(CURDIR)/tools:$$PYTHONPATH $(MAKE) -C test SRC_DIR=$(DIR) PROJECT_SOURCES='top.v station.v engine.v control.v primitives.v $(MODELS)' COMPILE_ARGS='-f $(CURDIR)/test/$(SIMDIR)/cmds.f $(FLAGS)' SIM_BUILD=$(SIMDIR) COCOTB_TEST_MODULES=peers COCOTB_RESULTS_FILE=$(DIR)/$(MODEL).xml
	python3 -m cocotb_tools.check_results $(DIR)/$(MODEL).xml

proof: prepare
	python3 weave/prove.py
	python3 formal/processor.py --weave > build/Weave.lean
	lean -j2 -s 65536 -DwarningAsError=true build/Weave.lean

fpga: prepare
	yosys -ql build/weave-synth.log -p 'read_verilog build/weave/[a-z]*.v fpga/bridge.v; synth_ecp5 -top bridge -json build/weave.json; check -assert'
	nextpnr-ecp5 --25k --package CABGA381 --freq 40 --seed 17 --json build/weave.json --report build/weave-route.json --log build/weave-route.log

.PHONY: check
check: prepare
	verilator --lint-only -Wall -Wno-DECLFILENAME --top-module tt_um_unlighter_rivet build/weave/[a-z]*.v
	PYTHONPATH=tools python3 weave/check.py
	PYTHONPATH=tools python3 weave/driver.py $(addprefix weave/examples/,uart.w filter.w spi.w receipt.w) -o build/weave/bridge.bin
