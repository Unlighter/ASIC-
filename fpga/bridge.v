/*
 * Copyright (c) 2026 Aditya Bhoj
 * SPDX-License-Identifier: Apache-2.0
 *
 * Signum - FPGA synthesis and placement wrapper.
 */

// Board-neutral wrapper for a placement experiment. Supply real pin
// constraints and check electrical compatibility before programming a board.
`default_nettype none
module bridge (
    input wire clock, reset_n, mosi, sck, cs_n,
    input wire [4:0] probe,
    output wire [7:0] status,
    inout wire [7:0] pins
);
    wire [7:0] data, oe;
    genvar i;
    generate
        for (i = 0; i < 8; i = i + 1) begin: pads
            assign pins[i] = oe[i] ? data[i] : 1'bz;
        end
    endgenerate
    tt_um_unlighter_weave2 chip (
        .clk(clock), .rst_n(reset_n), .ena(1'b1),
        .ui_in({probe, cs_n, sck, mosi}), .uo_out(status),
        .uio_in(pins), .uio_out(data), .uio_oe(oe)
    );
endmodule
