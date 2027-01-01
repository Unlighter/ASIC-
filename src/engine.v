/*
 * Copyright (c) 2026 Aditya Bhoj
 * SPDX-License-Identifier: Apache-2.0
 *
 * Signum - Protocol processor and byte data path.
 *
 * The instruction word selects an ALU operation, timed pin action or
 * mailbox transfer. Only the retirement logic may commit its effects.
 * See docs/isa.md for encodings and timing.
 */

// Four instances execute unrelated images. Neither a stalled transfer
// nor an exception may update a register or fire an external operation.
`default_nettype none
module signum_engine (
    input wire clk, reset, start, stop,
    input wire [7:0] entry, vector, inputs, incoming,
    input wire [8:0] length,
    input wire rx_valid, tx_free, writable, launchable,
    input wire [31:0] ins,
    input wire [2:0] inspect,
    output wire [7:0] address, outgoing, debug,
    output wire send_byte, receive_byte, stage, release_peer,
    output wire [31:0] patch,
    output reg active, handling, marker,
    output reg [3:0] pads,
    output reg [7:0] pc, epc, cause, errors, shift,
    output reg [31:0] crc
);
    reg [7:0] regs [0:7];
    reg [31:0] polynomial;
    reg [11:0] pause, age;
    wire [4:0] op = ins[31:27];
    wire [2:0] d = ins[26:24];
    wire [7:0] k = ins[7:0];
    wire [7:0] x = regs[d];
    wire [7:0] y = regs[ins[23:21]];
    wire [7:0] alu;
    signum_register_op math(ins[3:0],x,y,alu);
    assign debug = regs[inspect];
    wire pin = inputs[d];
    wire [3:0] action = pin ? ins[19:16] : ins[23:20];
    wire edge_op = op[4:2] == 5;
    wire [31:0] folded;
    wire sample = op == 22 ? action[0] : pin;
    signum_fold feedback(crc,polynomial,sample,folded);
    wire [7:0] next_pc = pc+1'b1;
    wire take = (op == 8 && (ins[20] || x == 0)) || (op == 9 && x != 0) ||
                (op == 10 && x != 1) || (op == 11 && x[ins[18:16]]) || op == 25;
    wire [7:0] successor = edge_op || op == 26 ? (pin ? k : ins[15:8]) :
                           take ? ins[15:8] : next_pc;
    wire match = pin == ins[20];
    wire blocked = (op == 12 && !rx_valid) || (op == 13 && !tx_free) ||
                   (op == 14 && !match) || (op == 28 && !writable) ||
                   (op == 29 && !launchable);
    wire alarm = op == 24 || (op == 27 && !match) || op == 31;
    wire legal = {1'b0,pc} < length;
    wire [11:0] new_age, new_pause;
    wire running, handler, retire, faulted;
    signum_control flow(
        reset,stop,start,active,handling,legal,vector != 255 && {1'b0,vector} < length,
        blocked,alarm,op==0,op==25,op==15,
        pc,entry,vector,successor,age,pause,ins[11:0],
        address,new_age,new_pause,running,handler,retire,faulted
    );
    assign send_byte = retire && op == 13;
    assign receive_byte = retire && op == 12;
    assign outgoing = x;
    assign stage = retire && op == 28;
    assign release_peer = retire && op == 29;
    assign patch = {regs[3],regs[2],regs[1],regs[0]};
    wire [7:0] reason = !legal ? 8'd1 : op == 31 ? 8'd2 :
                        op == 24 ? k : op == 27 ? 8'd3 : {3'b100,op};
    reg [7:0] port;
    always @* begin
        case (k[3:0])
            0: port = inputs;
            1: port = shift;
            2: port = cause;
            3: port = epc;
            4: port = errors;
            5: port = {4'b0,pads};
            6: port = {7'b0,handling};
            8: port = crc[7:0];
            9: port = crc[15:8];
            10: port = crc[23:16];
            11: port = crc[31:24];
            default: port = 0;
        endcase
    end

    integer i;
    always @(posedge clk) begin
        active <= running;
        handling <= handler;
        pc <= reset ? 0 : address;
        age <= new_age;
        pause <= new_pause;
        if (reset || (start && !active)) begin
            epc <= 0;
            cause <= 0;
            errors <= 0;
            shift <= 0;
            polynomial <= 0;
            crc <= 0;
            pads <= 0;
            marker <= 0;
            for (i=0;i<8;i=i+1) regs[i] <= 0;
        end else begin
            if (faulted) begin
                epc <= pc;
                cause <= reason;
                if (errors!=255) errors <= errors + 1'b1;
            end
            if (!running || faulted) begin
                pads <= 0;
                marker <= 0;
            end else if (retire) begin
                case (op)
                    1: regs[d] <= k;
                    2: regs[d] <= x+k;
                    3: regs[d] <= x^k;
                    4: regs[d] <= x&k;
                    5: regs[d] <= alu;
                    6: regs[d] <= port;
                    7: pads <= ins[20] ? x[3:0] : k[3:0];
                    10: regs[d] <= x-1'b1;
                    12: regs[d] <= incoming;
                    16: polynomial <= {polynomial[23:0],k};
                    17: crc <= {crc[23:0],k};
                    18: shift <= x;
                    19: marker <= k[0];
                    20,21,22,23: begin
                        pads <= action;
                        if (op == 21 || op == 22) crc <= folded;
                        if (op != 20) shift <= {shift[6:0],op==21 && pin};
                    end
                    30: regs[d] <= {x[6:0],inputs[k[2:0]]};
                    default: begin end
                endcase
            end
        end
    end
endmodule
