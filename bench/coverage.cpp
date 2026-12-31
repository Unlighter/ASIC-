/*
 * Copyright (c) 2026 Aditya Bhoj
 * SPDX-License-Identifier: Apache-2.0
 *
 * Signum - Timed Verilator coverage runner.
 */

// Run the timed Verilog stimulus to completion, including on older versions
// of Verilator whose generated main doesn't flush the coverage database.
#include "Vstep.h"
#include "verilated_cov.h"

int main(int argc, char **argv) {
    VerilatedContext context;
    context.commandArgs(argc, argv);
    Vstep bench(&context);
    while (!context.gotFinish()) {
        bench.eval();
        if (!bench.eventsPending()) break;
        context.time(bench.nextTimeSlot());
    }
    bench.final();
    VerilatedCov::write("coverage.dat");
    return context.gotFinish() ? 0 : 1;
}
