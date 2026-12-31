# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Processor verification, firmware replay and FPGA targets.

# Included by the submission Makefile. Run all targets from the root.
.PHONY: prepare pins ihp proof fpga
prepare:
	python3 weave/v2/build.py

ihp: prepare
	cp test/RM_*.v build/weave2/
	$(MAKE) pins MODEL=ihp

MODEL ?= inferred
DIR := $(CURDIR)/build/weave2
SIMDIR := sim_build/weave2-$(MODEL)
ifeq ($(MODEL),ihp)
MODELS := RM_IHPSG13_1P_core_behavioral_bm_bist.v RM_IHPSG13_1P_256x32_c2_bm_bist.v
FLAGS := -DWEAVE_IHP -DFUNCTIONAL
endif
SUITE ?= peers,bus,links
pins: prepare
	PYTHONPATH=$(CURDIR)/boot:$(CURDIR)/weave/v2:$(CURDIR)/weave:$(CURDIR)/tools:$$PYTHONPATH $(MAKE) -C test SRC_DIR=$(DIR) PROJECT_SOURCES='top.v flash.v wire.v station.v engine.v control.v primitives.v $(MODELS)' COMPILE_ARGS='-f $(CURDIR)/test/$(SIMDIR)/cmds.f $(FLAGS)' SIM_BUILD=$(SIMDIR) COCOTB_TEST_MODULES=$(SUITE) COCOTB_RESULTS_FILE=$(DIR)/$(MODEL)$(SUFFIX).xml
	python3 -m cocotb_tools.check_results $(DIR)/$(MODEL)$(SUFFIX).xml

proof: prepare
	lean -j2 -DwarningAsError=true formal/Aperture.lean
	python3 weave/v2/check.py
	python3 weave/v2/extract.py > build/Boot.lean
	lean -j2 -s 65536 -DwarningAsError=true build/Boot.lean
	python3 formal/processor.py > build/Weave.lean
	lean -j2 -s 65536 -DwarningAsError=true -o build/Weave.olean build/Weave.lean
	python3 weave/read_register.py 0x52 0x37 4 --forward > build/register.w
	python3 weave/certify.py build/register.w > build/Drain.lean
	LEAN_PATH=build lean -j2 -s 65536 -DwarningAsError=true build/Drain.lean
	@set -e; for bad in 'drive z1' 'drive r2' 'shiftout 7 10 zz 0 0' 'edge 2 zz 01 0 0'; do \
		echo "$$bad" > build/bad.w; \
		python3 weave/certify.py build/bad.w > build/Bad.lean; \
		if LEAN_PATH=build lean -j2 -s 65536 build/Bad.lean >build/bad.log 2>&1; then exit 1; fi; \
		grep -q 'firmware.all safeWord = true' build/bad.log; \
		grep -q '^is false' build/bad.log; echo "Rejected $$bad"; \
	done

fpga: prepare
	yosys -ql build/weave2-synth.log -p 'read_verilog build/weave2/[a-z]*.v fpga/bridge.v; synth_ecp5 -top bridge -json build/weave2.json; check -assert'
	nextpnr-ecp5 --25k --speed 8 --package CABGA381 --freq 50 --seed 17 --json build/weave2.json --report build/weave2-route.json --log build/weave2-route.log

.PHONY: check
check: prepare
	PYTHONPATH=tools python3 weave/check.py
	verilator --lint-only -Wall -Wno-DECLFILENAME --top-module tt_um_unlighter_weave2 build/weave2/[a-z]*.v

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
	cmp build/weave2/routes.json evidence/routes.json
	PYTHONPATH=weave:tools python3 weave/v2/challenge.py

mutations:
	python3 weave/v2/mutation.py --check

.PHONY: adapter
adapter:
	$(MAKE) pins SUITE=adapter_test SUFFIX=-adapter
	python3 weave/v2/adapter_decode.py
