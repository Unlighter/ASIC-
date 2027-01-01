/*
 * Copyright (c) 2026 Aditya Bhoj
 * SPDX-License-Identifier: Apache-2.0
 *
 * Signum - Selectable simulation and FPGA instruction memory.
 */

// Portable synchronous SRAM model for simulation and FPGA synthesis.
`default_nettype none
module signum_bank (
    input wire clk, write,
    input wire [7:0] address,
    input wire [31:0] data,
    output wire [31:0] result
);
`ifdef SIGNUM_IHP
    RM_IHPSG13_1P_256x32_c2_bm_bist mem(
        .A_CLK(clk), .A_MEN(1'b1), .A_WEN(write), .A_REN(!write),
        .A_ADDR(address), .A_DIN(data), .A_DOUT(result), .A_BM(32'hffffffff),
        .A_DLY(1'b1), .A_BIST_CLK(1'b0), .A_BIST_EN(1'b0),
        .A_BIST_MEN(1'b0), .A_BIST_WEN(1'b0), .A_BIST_REN(1'b0),
        .A_BIST_ADDR(8'b0), .A_BIST_DIN(32'b0), .A_BIST_BM(32'b0));
`else
    reg [31:0] ram [0:255];
    reg [31:0] q;
    always @(posedge clk) begin
        if (write) ram[address] <= data;
        else q <= ram[address];
    end
    assign result = q;
`endif
endmodule
