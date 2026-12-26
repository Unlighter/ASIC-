#!/usr/bin/env bash
set -euo pipefail
mkdir -p build
sed '/^endmodule/e cat test/observe.vh' test/tb.v > build/observe.v
sources=("$PWD"/src/*.v "$PWD/build/observe.v")
unset RIVET_EXTENDED COCOTB_TEST_FILTER
make -C test SIM_BUILD=sim_build/observe VERILOG_SOURCES="${sources[*]}" \
    COCOTB_RESULTS_FILE="$PWD/build/observe.xml"
python3 -m cocotb_tools.check_results build/observe.xml
python3 tools/capture.py
