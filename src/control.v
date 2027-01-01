/*
 * Copyright (c) 2026 Aditya Bhoj
 * SPDX-License-Identifier: Apache-2.0
 *
 * Signum - Instruction retirement, stalls and exception dispatch.
 */

// The only authority to retire an instruction. The same address feeds
// both the PC register and the synchronous program store on this edge.
`default_nettype none
module signum_control (
    input wire reset, stop, start, active, handling, legal, has_vector,
    input wire blocked, alarm, halt, recover, sleep_op,
    input wire [7:0] pc, entry, vector, successor,
    input wire [11:0] age, pause, limit,
    output wire [7:0] address,
    output wire [11:0] new_age, new_pause,
    output wire running, handler, retire, faulted
);
    wire issue = !reset && !stop && active && pause == 0;
    wire launch = !reset && !stop && !active && start;
    assign faulted = issue && (!legal || alarm || (blocked && age >= limit));
    wire catch_fault = faulted && !handling && has_vector;
    assign retire = issue && legal && !blocked && !alarm && !halt;
    assign running = launch || catch_fault ||
                     (!reset && !stop && active && !faulted && !(issue && halt));
    assign handler = catch_fault || (running && active && handling && !(retire && recover));
    assign address = launch ? entry : catch_fault ? vector : retire ? successor : pc;
    assign new_age = issue && blocked && !faulted && !halt ? age + 1'b1 : 0;
    assign new_pause = !running || launch ? 0 : pause != 0 ? pause - 1'b1 :
                       (retire && sleep_op) ? limit : 0;
endmodule

module signum_fold (
    input wire [31:0] crc, polynomial,
    input wire sample,
    output wire [31:0] folded
);
    assign folded = {crc[30:0],1'b0} ^ ({32{crc[31] ^ sample}} & polynomial);
endmodule

// One independent elastic slot per directed link. No combinational
// ready chain around the ring. A full slot takes one clock to drain.
module signum_slot (
    input wire clk, reset, push, pop,
    input wire [7:0] data,
    output reg valid,
    output reg [7:0] value
);
    always @(posedge clk) begin
        if (reset) begin valid <= 0; value <= 0; end
        else if (valid) begin
            if (pop) valid <= 0;
        end else if (push) begin valid <= 1; value <= data; end
    end
endmodule
