#!/usr/bin/env bash
# Exercise startup and the first transaction before a physical build finishes.
set -euo pipefail
mkdir -p build
yosys -ql build/generic.log -p 'read_verilog src/*.v; synth -noabc -top tt_um_unlighter_rivet -flatten; check -assert; write_verilog -noattr build/generic.v'
make -C test SIM_BUILD=sim_build/generic VERILOG_SOURCES="$PWD/build/generic.v $PWD/test/tb.v" COCOTB_RESULTS_FILE="$PWD/build/generic.xml"
python3 -m cocotb_tools.check_results build/generic.xml
