/*
 * Copyright (c) 2026 Aditya Bhoj
 * SPDX-License-Identifier: Apache-2.0
 *
 * Signum - Program loading, host readback and peer handoff.
 *
 * Combine the processor with a private 1 KiB program store. The host
 * loads a word in two halves. A delegated upload instead accepts whole
 * words from the preceding station until the grant is exhausted.
 */

// The SPI host owns an idle store unless it explicitly grants the
// preceding engine a single bounded upload. No running store is writable.
`default_nettype none
module signum_station (
    input wire clk, reset, accept, selected, group_start, stop,
    input wire [7:0] command,
    input wire [15:0] value,
    input wire [4:0] pins,
    input wire [7:0] incoming,
    input wire rx_valid, tx_free, writable, launchable,
    input wire peer_write, peer_launch,
    input wire [31:0] peer_data,
    output wire ready, can_write, can_launch, active, marker, handling,
    output wire send_byte, receive_byte, stage, release_peer,
    output wire [31:0] patch,
    output wire [7:0] outgoing,
    output wire [3:0] pads,
    output reg prepared,
    output reg [15:0] reply
);
    reg [8:0] length, grant;
    reg half;
    reg [15:0] low;
    reg [7:0] entry, vector;
    wire [7:0] address, pc, debug, epc, cause, errors, shift;
    wire [31:0] crc, ins;
    wire [7:0] inputs = {shift[7],tx_free,rx_valid,pins};
    wire [3:0] cmd = command[3:0];
    reg pending, pending_start;
    reg [31:0] pending_word;
    reg [7:0] pending_address;
    wire open = !pending_start && !active && grant==0;
    wire loaded = !half && {1'b0,entry}<length;
    assign ready = open && loaded && !pending;
    assign can_write = !accept && !active && length<grant;
    assign can_launch = !pending_start && !accept && !active && grant!=0 && length==grant && loaded;
    wire start = group_start || (pending_start && !stop);
    wire [15:0] ack = {8'h5a,command};
    // The loader needs one permission bit. Keep the debug read mux and
    // the wide SPI acknowledgement comparison off the store write path.
    always @* begin
        case (cmd)
            1: prepared = !active && !pending_start;
            2: prepared = open && !half && length<256;
            3: prepared = open && half && length<256;
            4: prepared = open;
            default: prepared = 0;
        endcase
    end
    wire grant_ok = open && !half && length==0 && value>0 && value<=256 &&
                    {8'd0,entry}<value;
    always @* begin
        reply = 16'he001;
        case (cmd)
            0: reply = {active,handling,half,grant!=0,rx_valid,tx_free,marker,|errors,pc};
            1,2,3,4: if (prepared) reply = ack;
            5: reply = {7'd0,length};
            6: reply = {shift,debug};
            7: reply = {cause,epc};
            8: reply = crc[15:0];
            9: reply = crc[31:16];
            10: reply = {errors,4'd0,pads};
            11: if (grant_ok) reply = ack;
            default: reply = 16'he001;
        endcase
    end

    wire host = accept && selected && (prepared || (cmd==11 && grant_ok));
    wire remote = peer_write && can_write;
    wire write = !reset && (remote || (host && cmd==3));
    wire [31:0] word = remote ? peer_data : {value,low};
    // Terminate the inter-station path at local registers. Delay a peer
    // launch too, so the final SRAM write always precedes the entry fetch.
    always @(posedge clk) begin
        pending <= write;
        pending_start <= !reset && peer_launch && can_launch;
        if (write) begin
            pending_address <= length[7:0];
            pending_word <= word;
        end
    end
    signum_bank store(clk,pending && !reset,pending ? pending_address : address,pending_word,ins);
    always @(posedge clk) begin
        if (reset) begin
            length <= 0;
            half <= 0;
            grant <= 0;
            low <= 0;
            entry <= 0;
            vector <= 255;
        end else begin
            if ((host && cmd==1) || (stop && grant!=0)) begin length <= 0; half <= 0; end
            if (host && cmd==2) begin low <= value; half <= 1; end
            if (write) begin length <= length+1'b1; half <= 0; end
            if (host && cmd==4) begin entry <= value[7:0]; vector <= value[15:8]; end
            if (host && cmd==11) grant <= value[8:0];
            if (start || stop || (host && cmd==1)) grant <= 0;
        end
    end
    signum_engine engine(
        clk,reset,start,stop,entry,vector,inputs,incoming,length,rx_valid,tx_free,
        writable,launchable,ins,value[2:0],address,outgoing,debug,
        send_byte,receive_byte,stage,release_peer,patch,active,handling,
        marker,pads,pc,epc,cause,errors,shift,crc
    );
endmodule
