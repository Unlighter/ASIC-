/*
 * Copyright (c) 2026 Aditya Bhoj
 * SPDX-License-Identifier: Apache-2.0
 *
 * Signum - Single-instruction fixture for differential testing.
 */

// One instruction input represents a word from the station's synchronous store.
// The Python driver advances its own PC and supplies the fetched word.
`timescale 1ns/1ps
module step;
    reg clk = 0, reset = 1, stop = 0, start = 0;
    reg [7:0] entry, vector, inputs, incoming;
    reg [8:0] length;
    reg rx_valid, tx_free, writable, launchable;
    reg [31:0] ins;
    reg [2:0] inspect;
    wire [7:0] address, outgoing, debug;
    wire send_byte, receive_byte, stage, release_peer;
    wire [31:0] patch;
    wire active, handling, marker;
    wire [3:0] pads;
    wire [7:0] pc, epc, cause, errors, shift;
    wire [31:0] crc;
    signum_engine dut(.*);
    wire [59:0] effect = {address, outgoing, debug, send_byte, receive_byte,
                          stage, release_peer, patch};
    wire [198:0] state = {active, handling, marker, pads, pc, epc, cause,
                          errors, shift, crc, dut.polynomial, dut.age, dut.pause,
                          dut.regs[7], dut.regs[6], dut.regs[5], dut.regs[4],
                          dut.regs[3], dut.regs[2], dut.regs[1], dut.regs[0]};
    reg [82:0] stimulus;
    reg [59:0] pre;
    reg [198:0] post;
    integer stream, n = 0;
    initial begin
        #1 clk = 1;
        #1 clk = 0;
        stream = $fopen("steps.txt", "r");
        if (stream == 0) $fatal(1, "no input");
        while ($fscanf(stream, "%h %h %h", stimulus, pre, post) == 3) begin
            {reset,stop,start,entry,vector,inputs,incoming,length,
             rx_valid,tx_free,writable,launchable,ins,inspect} = stimulus;
            #1;
            if (effect !== pre) $fatal(1, "step %0d effects %h expected %h", n, effect, pre);
            clk = 1;
            #1;
            if (state !== post) $fatal(1, "step %0d state %h expected %h", n, state, post);
            clk = 0;
            n = n+1;
        end
        $display("%0d processor steps matched", n);
        $finish;
    end
endmodule
