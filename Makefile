SHELL := /bin/bash
.PHONY: check rtl lint synthesis proof formal
check: lint synthesis rtl timing mutate protocols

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
vectors: windows
	mkdir -p build
	PYTHONPATH=tools python3 test/negative.py
	PYTHONPATH=tools python3 test/witness_check.py
	PYTHONPATH=tools python3 test/masks.py
	PYTHONPATH=tools python3 test/vectors.py
	iverilog -g2012 -s lane_tb -o build/lane test/lane_tb.v src/lane.v
	vvp build/lane
	node test/lab.js
	node test/machine.js

.PHONY: timing
timing: vectors
	ocamlc -o build/timing tools/timing.ml
	build/timing build/uart_tx.bin=2172 build/uart40_tx.bin=3472 build/spi{0,1,2,3}.bin=210 \
	  build/ws2812.bin=250 build/manchester.bin=402 build/jtag_shift.bin=226 \
	  build/edge_capture.bin=130 build/usb_ls_ack.bin=306 build/swd_shift.bin=210 \
	  build/onewire_write.bin=14002 build/gray.bin=63 build/smbus_pec.bin=20 build/dmx_slot.bin=1762 build/dmx_start.bin=6241
	! build/timing build/uart_tx.bin=2171
	! build/timing build/uart_rx.bin=2172

proof: gates
	mkdir -p build
	cat formal/Contracts.lean > build/Check.lean
	PYTHONPATH=tools python3 formal/bind.py >> build/Check.lean
	cat formal/Binaries.lean >> build/Check.lean
	lean -DwarningAsError=true build/Check.lean
	sed 's/def uart_tx : List Nat := \[273,/def uart_tx : List Nat := [272,/' build/Check.lean > build/Mutant.lean
	! lean build/Mutant.lean > build/rejected.log
	grep 'error:' build/rejected.log

.PHONY: gates
gates:
	mkdir -p build/changed
	python3 formal/extract.py > build/Gates.lean
	cat formal/Links.lean formal/Relay.lean >> build/Gates.lean
	lean -s 65536 -DwarningAsError=true build/Gates.lean
	cp src/{usb,lane,relay,project,witness}.v build/changed/
	sed 's/edb88320/edb88321/' src/ethernet.v > build/changed/ethernet.v
	python3 formal/extract.py build/changed > build/Broken.lean
	cat formal/Links.lean formal/Relay.lean >> build/Broken.lean
	! lean -s 65536 build/Broken.lean > build/counterexample.log
	grep -i 'counterexample' build/counterexample.log

formal:
	mkdir -p build
	python3 formal/ports.py
	python3 formal/queue.py
	sby -f -d build/queues formal/queues.sby
	sby -f -d build/usb formal/ports.sby usb
	sby -f -d build/ethernet formal/ports.sby ethernet
	sby -f -d build/formal formal/lane.sby
	sby -f -d build/witness formal/witness.sby

.PHONY: fpga bench
fpga:
	mkdir -p build
	yosys -ql build/ecp5.log -p 'read_verilog src/*.v fpga/bridge.v; synth_ecp5 -top bridge -json build/fpga.json'
	nextpnr-ecp5 --25k --package CABGA381 --freq 40 --seed 17 --json build/fpga.json --report build/route.json --log build/route.log

bench: protocols
	mkdir -p build
	python3 tools/bundle.py
	cmp build/Rivet.html lab/Rivet.html
	cmp build/examples.js lab/examples.js
	cmp build/routers.js lab/routers.js
	cmp build/cases.js lab/cases.js
	cmp build/rules.js lab/rules.js
	python3 test/compiler.py
	node test/router.js
	google-chrome --headless --disable-gpu --dump-dom "file://$(CURDIR)/build/Rivet.html" >build/rendered.html
	grep -q "Reply at t=9" build/rendered.html
	grep -q 'Reply · 640 ns' build/rendered.html
	grep -q 'width 0 1 11 15' build/rendered.html
	grep -q "RX a6" build/rendered.html

.PHONY: windows
windows:
	mkdir -p build
	node test/witness.js
	PYTHONPATH=tools python3 test/scenes_check.py
	iverilog -g2012 -s window_tb -o build/window test/window_tb.v src/witness.v
	vvp build/window

.PHONY: mutate
mutate: windows
	python3 test/mutants.py

.PHONY: campaign generic
campaign: router
	mkdir -p build
	PYTHONPATH=tools python3 test/vectors.py
	bash test/record.sh
	python3 test/campaign.py
	python3 test/router_mutants.py
	cmp build/relay_campaign/results.csv evidence/relay-mutations.csv

generic:
	bash test/netlist.sh

.PHONY: captures
captures:
	bash test/capture.sh
	cmp build/captures.js lab/captures.js

.PHONY: router protocols refinement
router:
	mkdir -p build
	PYTHONPATH=tools python3 test/router_vectors.py
	iverilog -g2012 -s router_tb -o build/router test/router_tb.v src/relay.v
	vvp build/router

protocols: router
	PYTHONPATH=tools python3 test/protocols.py
	vvp build/router +vectors=build/packets.txt
	PYTHONPATH=tools python3 test/receivers.py
	vvp build/router +vectors=build/receivers.txt
	PYTHONPATH=tools python3 test/lines.py
	vvp build/router +vectors=build/lines.txt
	PYTHONPATH=tools python3 test/records.py
	vvp build/router +vectors=build/records.txt
	PYTHONPATH=tools python3 test/structured_check.py
	vvp build/router +vectors=build/structured.txt
	PYTHONPATH=tools python3 test/writers.py
	vvp build/router +vectors=build/writers.txt
	PYTHONPATH=tools python3 test/demos.py
	vvp build/router +vectors=build/demos.txt

refinement:
	mkdir -p build
	python3 formal/step.py
	PYTHONPATH=tools python3 formal/bridge.py
	python3 formal/fabric.py
	python3 formal/descriptor.py
	python3 formal/logic.py
	grep 'Equivalence successfully proven' build/logic.log

.PHONY: equivalence
equivalence:
	mkdir -p build
	yosys -ql build/nofsm.log formal/synthesis.ys
	tail -12 build/nofsm.log

.PHONY: decode
decode: sustained bursts captures
	vvp build/lane +sample
	vvp build/router +vectors=build/demos.txt +sample
	python3 test/decode.py

.PHONY: sustained
sustained: vectors protocols
	$(MAKE) -C test COCOTB_TEST_MODULES=sustained SIM_BUILD=sim_build/stream COCOTB_RESULTS_FILE=$(CURDIR)/build/stream.xml
	python3 -m cocotb_tools.check_results build/stream.xml

.PHONY: bursts
bursts:
	mkdir -p build
	$(MAKE) -C test COCOTB_TEST_MODULES=bursts SIM_BUILD=sim_build/bursts COCOTB_RESULTS_FILE=$(CURDIR)/build/bursts.xml
	python3 -m cocotb_tools.check_results build/bursts.xml

.PHONY: encoded
encoded:
	mkdir -p build
	python3 formal/encoded.py
	tail -12 build/encoded.log

.PHONY: processor
processor:
	mkdir -p build
	python3 formal/processor.py >build/Processor.lean
	lean -j2 -s 65536 -DwarningAsError=true build/Processor.lean

.PHONY: reach reach-src reach-fpga
reach-src:
	mkdir -p build/reach
	python3 reach/integrate.py
	verilator --lint-only -Wall -Wno-DECLFILENAME -Wno-UNUSEDSIGNAL --top-module tt_um_unlighter_rivet build/reach/{lane,witness,usb,ethernet,relay,rmii,core,project}.v

reach: reach-src
	PYTHONPATH=$(CURDIR)/reach:$(CURDIR)/tools:$$PYTHONPATH $(MAKE) -C test SRC_DIR=$(CURDIR)/build/reach PROJECT_SOURCES='lane.v witness.v usb.v ethernet.v relay.v rmii.v core.v project.v' SIM_BUILD=sim_build/reach COCOTB_TEST_MODULES=ports COCOTB_RESULTS_FILE=$(CURDIR)/build/reach.xml
	python3 -m cocotb_tools.check_results build/reach.xml

reach-fpga: reach-pipeline
	yosys -ql build/reach-synth.log -p 'read_verilog build/reach-fpga/[a-z]*.v fpga/bridge.v; synth_ecp5 -top bridge -json build/reach.json; check -assert'
	nextpnr-ecp5 --25k --package CABGA381 --freq 50 --seed 17 --json build/reach.json --report build/reach-route.json --log build/reach-route.log

.PHONY: reach-ihp
reach-ihp: reach-src
	python3 reach/pdk.py
	PYTHONPATH=$(CURDIR)/reach:$(CURDIR)/tools:$$PYTHONPATH $(MAKE) -C test SRC_DIR=$(CURDIR)/build/reach PROJECT_SOURCES='lane.v witness.v usb.v ethernet.v relay.v rmii.v core.v project.v RM_IHPSG13_1P_core_behavioral_bm_bist.v RM_IHPSG13_1P_256x32_c2_bm_bist.v' COMPILE_ARGS='-DREACH_IHP -DFUNCTIONAL -f $(CURDIR)/test/sim_build/ihp/cmds.f' SIM_BUILD=sim_build/ihp COCOTB_TEST_MODULES=ports COCOTB_RESULTS_FILE=$(CURDIR)/build/ihp.xml
	python3 -m cocotb_tools.check_results build/ihp.xml

.PHONY: reach-pipeline reach-fpga-test
reach-pipeline:
	python3 reach/integrate.py --ecp5
	verilator --lint-only -Wall -Wno-DECLFILENAME -Wno-UNUSEDSIGNAL --top-module tt_um_unlighter_rivet build/reach-fpga/*.v

reach-fpga-test: reach-pipeline
	PYTHONPATH=$(CURDIR)/reach:$(CURDIR)/tools:$$PYTHONPATH $(MAKE) -C test SRC_DIR=$(CURDIR)/build/reach-fpga PROJECT_SOURCES='lane.v witness.v usb.v ethernet.v relay.v rmii.v core.v project.v' SIM_BUILD=sim_build/pipeline COCOTB_TEST_MODULES=ports COCOTB_RESULTS_FILE=$(CURDIR)/build/pipeline.xml
	python3 -m cocotb_tools.check_results build/pipeline.xml

.PHONY: reach-proof die
reach-proof: reach-src reach-pipeline
	python3 reach/prove.py
	python3 reach/certificate.py
	python3 formal/extract.py build/reach --reach >build/High.lean
	cat reach/High.lean >>build/High.lean
	lean -DwarningAsError=true build/High.lean

die:
	python3 tools/die.py
	cmp build/Die.html lab/Die.html

.PHONY: field field-proof field-gates
field-proof:
	mkdir -p build
	PYTHONPATH=tools python3 test/symbols_check.py
	cmp build/decoder-edits.csv evidence/decoder-edits.csv
	lean -DwarningAsError=true build/Symbols.lean

field:
	PYTHONPATH=tools python3 test/field.py
	$(MAKE) -C test COCOTB_TEST_MODULES=reprogram,fault_injector SIM_BUILD=sim_build/field COCOTB_RESULTS_FILE=$(CURDIR)/build/field.xml
	python3 -m cocotb_tools.check_results build/field.xml

field-gates: field
	PYTHONPATH=tools python3 test/field.py --gates
	cmp build/field/pins.raw build/field-gl/pins.raw
