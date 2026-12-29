# Invoke from the repository root with make -f weave/v2/Makefile.
.PHONY: prepare pins ihp proof fpga
prepare:
	python3 weave/v2/build.py

ihp: prepare
	mkdir -p build/reach
	python3 reach/pdk.py
	cp build/reach/RM_*.v build/weave2/
	$(MAKE) -f weave/v2/Makefile pins MODEL=ihp

MODEL ?= inferred
DIR := $(CURDIR)/build/weave2
SIMDIR := sim_build/weave2-$(MODEL)
ifeq ($(MODEL),ihp)
MODELS := RM_IHPSG13_1P_core_behavioral_bm_bist.v RM_IHPSG13_1P_256x32_c2_bm_bist.v
FLAGS := -DREACH_IHP -DFUNCTIONAL
endif
SUITE ?= peers,bus,links
pins: prepare
	PYTHONPATH=$(CURDIR)/boot:$(CURDIR)/weave/v2:$(CURDIR)/weave:$(CURDIR)/tools:$$PYTHONPATH $(MAKE) -C test SRC_DIR=$(DIR) PROJECT_SOURCES='top.v flash.v wire.v station.v engine.v control.v primitives.v $(MODELS)' COMPILE_ARGS='-f $(CURDIR)/test/$(SIMDIR)/cmds.f $(FLAGS)' SIM_BUILD=$(SIMDIR) COCOTB_TEST_MODULES=$(SUITE) COCOTB_RESULTS_FILE=$(DIR)/$(MODEL)$(SUFFIX).xml
	python3 -m cocotb_tools.check_results $(DIR)/$(MODEL)$(SUFFIX).xml

proof: prepare
	python3 weave/v2/check.py
	python3 weave/v2/extract.py > build/Boot.lean
	lean -j2 -s 65536 -DwarningAsError=true build/Boot.lean

fpga: prepare
	yosys -ql build/weave2-synth.log -p 'read_verilog build/weave2/[a-z]*.v fpga/bridge.v; synth_ecp5 -top bridge -json build/weave2.json; check -assert'
	nextpnr-ecp5 --25k --speed 8 --package CABGA381 --freq 50 --seed 17 --json build/weave2.json --report build/weave2-route.json --log build/weave2-route.log

.PHONY: check
check: prepare
	verilator --lint-only -Wall -Wno-DECLFILENAME --top-module tt_um_unlighter_rivet build/weave2/[a-z]*.v

.PHONY: studio replay
studio:
	python3 weave/v2/wasm.py
	python3 weave/v2/bundle.py

replay: studio
	python3 weave/v2/labtest.py
	python3 weave/v2/decode.py

.PHONY: routes mutations
routes: prepare
	PYTHONPATH=tools python3 test/protocols.py
	PYTHONPATH=tools python3 test/structured_check.py
	PYTHONPATH=tools python3 test/records.py
	PYTHONPATH=weave:tools python3 weave/v2/routes.py
	cmp build/weave2/routes.json weave/v2/routes.json
	PYTHONPATH=weave:tools python3 weave/v2/challenge.py

mutations:
	python3 weave/v2/mutation.py --check

.PHONY: adapter
adapter:
	$(MAKE) -f weave/v2/Makefile pins SUITE=adapter_test SUFFIX=-adapter
	python3 weave/v2/adapter_decode.py
