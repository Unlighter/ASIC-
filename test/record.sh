#!/usr/bin/env bash
set -euo pipefail
mkdir -p build
sed '/^endmodule/e cat test/record.vh' test/tb.v > build/record.v
sources=("$PWD"/src/*.v "$PWD/build/record.v")
RIVET_EXTENDED=1 make -C test SIM_BUILD=sim_build/record VERILOG_SOURCES="${sources[*]}" \
    COCOTB_RESULTS_FILE="$PWD/build/record.xml" COCOTB_TEST_FILTER='usb_enumeration\|manchester_filter'
python3 -m cocotb_tools.check_results build/record.xml
