/*
 * Copyright (c) 2026 Aditya Bhoj
 * SPDX-License-Identifier: Apache-2.0
 *
 * Signum - Two-bit symbol decoder and frame check.
 *
 * When enabled, take each pair from station D in pin order, bit 6
 * first. Feed the table and the frame checker from the same stream.
 */

// The receiver consumes one aligned pair on each valid clock.
// Table rows are {reject, emit, next state}. CRC covers payload plus FCS.
`default_nettype none
module signum_crc2(input wire [31:0] crc, input wire [1:0] pair,
                 output wire [31:0] folded);
    localparam POLY = 32'hedb88320;
    wire [31:0] first = {1'b0,crc[31:1]} ^ ({32{crc[0]^pair[0]}} & POLY);
    assign folded = {1'b0,first[31:1]} ^ ({32{first[0]^pair[1]}} & POLY);
endmodule

module signum_wire (
    input wire clk, reset, accept, valid,
    input wire [1:0] pair,
    input wire [7:0] command,
    input wire [15:0] value,
    output wire enabled,
    output wire [3:0] events,
    output reg [15:0] reply
);
    reg [5:0] mode;
    reg [13:0] limit, offset;
    reg [15:0] pattern, injury;
    reg [5:0] rows [0:63];
    reg [13:0] count, last_count;
    reg [3:0] state, last_state;
    reg [31:0] crc, last_crc;
    reg [5:0] errors, reason;
    reg [15:0] field;
    reg [3:0] remaining;
    reg busy, emitted, passed, failed, injected;
    reg [7:0] hits, misses;
    wire [15:0] ack = {8'h5a,command};
    assign enabled = mode[0];
    assign events = {injected,emitted,failed,passed};
    wire stream = enabled && valid;
    wire locked = busy || stream;
    wire table_command = command[7:6]==2'b10;
    wire config_ok = !locked && value[15:6]==0;
    always @* begin
        reply = 16'he050;
        case (command)
            8'h50: if (config_ok || value==0) reply = ack;
            8'h51,8'h52: if (!enabled && value[15:14]==0) reply = ack;
            8'h53,8'h54: if (!enabled) reply = ack;
            8'h55: reply = {mode,last_state,reason};
            8'h56: reply = {busy,enabled,last_count};
            8'h57: reply = last_crc[15:0];
            8'h58: reply = last_crc[31:16];
            8'h59: reply = {misses,hits};
            default: if (table_command && !enabled && value[15:6]==0) reply = ack;
        endcase
    end
    wire configure = accept && reply==ack && (table_command || command<=8'h54);
    integer i;
    always @(posedge clk) begin
        if (reset) begin
            mode <= 0;
            limit <= 0;
            offset <= 0;
            pattern <= 0;
            injury <= 0;
            for (i=0;i<64;i=i+1) rows[i] <= 0;
        end else if (configure) begin
            case (command)
                8'h50: mode <= value[5:0];
                8'h51: limit <= value[13:0];
                8'h52: offset <= value[13:0];
                8'h53: pattern <= value;
                8'h54: injury <= value;
                default: rows[command[5:0]] <= value[5:0];
            endcase
        end
    end

    wire flip = mode[5] && count==injury[13:0] && !errors[5];
    wire [1:0] symbol = pair ^ (flip ? injury[15:14] : 2'b00);
    wire [5:0] step = rows[{state,symbol}];
    wire preamble = mode[1] && count<32;
    wire bad_header = preamble && symbol!=(count==31 ? 2'b11 : 2'b01);
    wire first_field = count==offset;
    wire [15:0] compare = first_field ? pattern : field;
    wire bad_field = mode[3] && (first_field || remaining!=0) && symbol!=compare[1:0];
    wire [31:0] folded;
    signum_crc2 update(crc,symbol,folded);
    wire [5:0] verdict = errors |
        {1'b0,1'b0,mode[3] && (count<=offset || remaining!=0),
         mode[2] && crc!=32'hdebb20e3,limit!=0 && count!=limit,mode[1] && count<32};

    always @(posedge clk) begin
        passed <= 0;
        failed <= 0;
        injected <= 0;
        emitted <= 0;
        if (reset || !stream || (configure && command==8'h50)) begin
            state <= 0;
            count <= 0;
            busy <= 0;
            errors <= 0;
            field <= 0;
            remaining <= 0;
            crc <= 32'hffffffff;
        end else begin
            busy <= 1;
            if (!(&count)) count <= count+1'b1;
            errors <= errors | {&count,mode[4] && step[5],bad_field,2'b0,bad_header};
            state <= mode[4] ? step[3:0] : 0;
            emitted <= mode[4] && step[4];
            injected <= flip && |injury[15:14];
            if (!preamble) crc <= folded;
            if (first_field || remaining!=0) begin
                field <= {2'b0,compare[15:2]};
                remaining <= first_field ? 4'd7 : remaining-1'b1;
            end
        end
        if (reset || (configure && command==8'h50)) begin
            hits <= 0;
            misses <= 0;
            last_state <= 0;
            last_count <= 0;
            last_crc <= 0;
            reason <= 0;
        end else if (busy && !stream) begin
            last_state <= state;
            last_count <= count;
            last_crc <= crc;
            reason <= verdict;
            passed <= verdict==0;
            failed <= verdict!=0;
            if (verdict==0 && hits!=255) hits <= hits+1'b1;
            if (verdict!=0 && misses!=255) misses <= misses+1'b1;
        end
    end
endmodule
