/*
 * Copyright (c) 2026 Aditya Bhoj
 * SPDX-License-Identifier: Apache-2.0
 *
 * Signum - Reprogrammable protocol emulator ASIC.
 *
 * Four programmable protocol engines on an 8 x 4 Tiny Tapeout tile.
 *
 * Each station owns two pins and a 256 x 32 instruction SRAM. Eight byte
 * registers, a shifter and a programmable CRC handle the data path. A trap
 * vector lets firmware recover from a timeout or a failed expectation.
 *
 * A ----> B ----> C ----> D     Each arrow carries a single-byte mailbox.
 * ^                       |     A station can upload a bounded program to
 * +-----------------------+     its idle successor with a host grant.
 *
 * Load stations over mode-0 SPI or boot from either of two flash slots.
 * A group launch starts the selected stations on the same clock edge.
 *
 * System
 *   clk           System clock
 *   rst_n         Asynchronous reset, active low
 *   ena           Project enable, held low to keep the stations in reset
 *
 * Pins
 *   ui_in[0]      Host MOSI / flash boot strap
 *   ui_in[1]      Host SCK
 *   ui_in[2]      Host CS_N
 *   ui_in[6:3]    Probes A through D, with flash MISO on ui_in[3]
 *   ui_in[7]      Shared input / symbol valid
 *   uo_out[0]     Host MISO, response to the preceding SPI command
 *   uo_out[1]     Marker A / flash SCK
 *   uo_out[2]     Marker B / flash MOSI
 *   uo_out[3]     Marker C
 *   uo_out[4]     Marker D / symbol output
 *   uo_out[5]     At least one station active
 *   uo_out[6]     At least one station in a handler
 *   uo_out[7]     Bad host frame / flash CS_N
 *   uio[1:0]      A                 uio[3:2]   B
 *   uio[5:4]      C                 uio[7:6]   D / symbol input
 *
 * The receiver disables both D output drivers while it owns uio[7:6].
 * See docs/info.md for reset and wiring, docs/isa.md for commands.
 */

// Host SPI is sampled in the system clock domain. CS rising commits
// exactly 32 clocks with a zero CRC-8 residue. All other frames are inert.
`default_nettype none
module tt_um_unlighter_signum (
    input wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input wire [7:0] uio_in,
    output wire [7:0] uio_out, uio_oe,
    input wire ena, clk, rst_n
);
    reg [1:0] release_pipe;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) release_pipe <= 0;
        else release_pipe <= {release_pipe[0],ena};
    wire reset = !release_pipe[1] || !ena;

    reg [10:0] meta, sync;
    reg last_cs, last_clk;
    wire cs = sync[10];
    wire sck = sync[9];
    wire mosi = sync[8];
    always @(posedge clk) begin
        if (reset) begin
            meta <= 11'h400;
            sync <= 11'h400;
            last_cs <= 1;
            last_clk <= 0;
        end else begin
            meta <= {ui_in[2:0], uio_in};
            sync <= meta;
            last_cs <= cs;
            last_clk <= sck;
        end
    end

    reg [31:0] packet;
    reg [5:0] bits;
    reg [7:0] crc;
    reg [15:0] response, shifter;
    reg bad_frame;
    wire finish = cs && !last_cs;
    wire host_accept = finish && bits == 32 && crc == 0;
    reg [4:0] probe_meta, probe;
    always @(posedge clk) begin
        probe_meta <= reset ? 0 : ui_in[7:3];
        probe <= reset ? 0 : probe_meta;
    end

    wire [15:0] answer, boot_value, wire_reply;
    wire [7:0] boot_op;
    wire owns, clear, select_n, tx, serial, fault, backup, used, commit;
    wire [3:0] events, prepared;
    wire boot_rejected;
    wire enabled;
    signum_flash loader(
        clk,reset,ui_in[0],probe[0],boot_rejected,
        owns,clear,select_n,tx,serial,fault,backup,used,commit,boot_op,boot_value
    );
    wire restart = reset || clear;
    wire accept = owns ? commit : host_accept;
    wire [7:0] command = owns ? boot_op : packet[31:24];
    wire [15:0] data = owns ? boot_value : packet[23:8];
    signum_wire receiver(
        clk,restart,accept,probe[4],sync[7:6],command,data,enabled,events,wire_reply
    );
    wire [3:0] local_input = enabled ? events : probe[3:0];
    wire [3:0] mask = data[3:0];
    wire [3:0] ready, active, handling, marker, push, pop, full;
    wire [3:0] can_write, can_launch, stage, release_peer;
    wire [7:0] outgoing [0:3];
    wire [7:0] mail [0:3];
    wire [31:0] patch [0:3];
    wire [15:0] reply [0:3];
    wire [7:0] drivers;
    wire group = data[15:4] == 0 && |mask;
    wire launch = command == 8'h40 && group && (ready & mask)==mask;
    // The loader only presents prepare commands and a final launch.
    assign boot_rejected = boot_op==8'h40 ? !launch : !prepared[boot_op[5:4]];
    wire stop = !owns && packet[31:24]==8'h41 && packet[23:12]==0 && |packet[11:8];
    wire flush = !owns && packet[31:24]==8'h42 && active == 0;
    assign answer = command[7:6]==0 ? reply[command[5:4]] :
                         launch || stop || flush ? {8'h5a,command} :
                         command == 8'h43 ? {full,handling,ready,active} :
                         command == 8'h44 ? {13'b0,fault,backup,used} :
                         command[7:4]==5 || command[7:6]==2'b10 ? wire_reply : 16'he040;
    genvar n;
    generate for (n=0;n<4;n=n+1) begin: stations
        localparam PREV = (n+3)%4;
        localparam NEXT = (n+1)%4;
        wire [3:0] pads;
        assign uio_out[2*n+:2] = pads[1:0];
        assign drivers[2*n+:2] = pads[3:2];
        signum_slot inbox(
            clk,restart || (accept && flush),push[PREV],pop[n],
            outgoing[PREV],full[n],mail[n]
        );
        signum_station core(
            clk,restart,accept,command[7:4]==n,accept && launch && mask[n],
            host_accept && stop && packet[8+n],command,data,
            {marker[PREV],probe[4],local_input[n],sync[2*n+:2]},mail[n],
            full[n],!full[NEXT],can_write[NEXT],can_launch[NEXT],
            stage[PREV],release_peer[PREV],patch[PREV],
            ready[n],can_write[n],can_launch[n],active[n],marker[n],handling[n],
            push[n],pop[n],stage[n],release_peer[n],patch[n],outgoing[n],pads,prepared[n],reply[n]
        );
    end endgenerate

    assign uio_oe = drivers & {8{rst_n && !restart && !owns}} & {{2{!enabled}},6'h3f};
    // Flash shares two marker pins. Once boot has been requested, CS
    // remains high in host mode, including after both slots fail.
    wire [3:0] indicators = {enabled ? events[2] : marker[3],marker[2:0]};
    assign uo_out = !rst_n || reset ? 8'h80 :
                    owns ? {select_n,4'b0,tx,serial,1'b0} :
                    {used || bad_frame,|handling,|active,indicators,shifter[15]};
    wire _unused = &{1'b0, packet[7:0]};
    wire feedback = crc[7] ^ mosi;

    always @(posedge clk) begin
        if (reset || owns) begin
            response <= 16'h5249;
            packet <= 0;
            shifter <= 0;
            crc <= 0;
            bits <= 0;
            bad_frame <= 0;
        end else if (cs) begin
            bits <= 0;
            crc <= 0;
            if (finish) begin
                bad_frame <= !accept;
                response <= !accept ? 16'he0ff : answer;
            end
        end else begin
            if (last_cs) shifter <= response;
            else if (last_clk && !sck) shifter <= {shifter[14:0],1'b0};
            if (!last_clk && sck) begin
                packet <= {packet[30:0],mosi};
                if (bits != 63) bits <= bits + 1'b1;
                crc <= {crc[6:0],1'b0} ^ (feedback ? 8'h07 : 8'h00);
            end
        end
    end

endmodule
