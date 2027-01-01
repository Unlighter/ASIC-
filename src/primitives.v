/*
 * Copyright (c) 2026 Aditya Bhoj
 * SPDX-License-Identifier: Apache-2.0
 *
 * Signum - Station SRAM, port buffers and register operations.
 *
 * Each bank is a single 256 x 32 IHP macro. Portable builds substitute
 * test/bank.v and keep the register operations below.
 */

`default_nettype none
module signum_bank (
    input wire clk, write,
    input wire [7:0] address,
    input wire [31:0] data,
    output wire [31:0] result
);

    wire [31:0] din, dout;
    genvar bit_index;
    generate for (bit_index=0; bit_index<32; bit_index=bit_index+1) begin : port_buffers
        (* keep *) sg13cmos5l_buf_4 wr(.A(data[bit_index]), .X(din[bit_index]));
        (* keep *) sg13cmos5l_buf_4 rd(.A(dout[bit_index]), .X(result[bit_index]));
    end endgenerate
    RM_IHPSG13_1P_256x32_c2_bm_bist mem(
        .A_CLK(clk), .A_MEN(1'b1), .A_WEN(write), .A_REN(!write),
        .A_ADDR(address), .A_DIN(din), .A_DOUT(dout), .A_BM(32'hffffffff),
        .A_DLY(1'b1), .A_BIST_CLK(1'b0), .A_BIST_EN(1'b0),
        .A_BIST_MEN(1'b0), .A_BIST_WEN(1'b0), .A_BIST_REN(1'b0),
        .A_BIST_ADDR(8'b0), .A_BIST_DIN(32'b0), .A_BIST_BM(32'b0));

endmodule

module signum_register_op (
    input wire [3:0] fn,
    input wire [7:0] a, b,
    output reg [7:0] result
);
    always @* begin
        case (fn)
            0: result = b;
            1: result = a + b;
            2: result = a - b;
            3: result = a ^ b;
            4: result = a & b;
            5: result = a | b;
            6: result = {a[6:0],1'b0};
            7: result = {1'b0,a[7:1]};
            8: result = {a[3:0],a[7:4]};
            9: result = {7'b0,a < b};
            10: result = {7'b0,a == b};
            11: result = {a[6:0],a[7]};
            12: result = {a[0],a[7:1]};
            13: result = {a[6:0],1'b0} ^ (a[7] ? b : 8'b0);
            14: result = {a[0],a[1],a[2],a[3],a[4],a[5],a[6],a[7]};
            15: result = ~a;
        endcase
    end
endmodule
