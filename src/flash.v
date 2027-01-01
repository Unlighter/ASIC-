/*
 * Copyright (c) 2026 Aditya Bhoj
 * SPDX-License-Identifier: Apache-2.0
 *
 * Signum - Serial flash startup and fallback controller.
 *
 * Try the primary slot first. Stage commands without starting stations
 * until the entire image passes validation. Clear incomplete state
 * before attempting the backup slot.
 */

// Read a pair of 32 KiB slots with mode-0 SPI. Only commands that prepare
// stopped programs may run before the whole slot passes its integrity checks.
// A bad attempt resets the station metadata before a backup can be loaded.
`default_nettype none
module signum_flash(
    input wire clk, reset, strap, miso, rejected,
    output wire owns, clear, select_n, mosi,
    output reg sck, fault, backup, used,
    output wire commit,
    output wire [7:0] command,
    output wire [15:0] value
);
    localparam ARM=0, GAP=1, REQUEST=2, HEADER=3, SIZE=4, BODY=5,
               CHECK=6, START=7, FAIL=8, IDLE=9;
    reg [3:0] state;
    reg [5:0] idle;
    reg [1:0] phase;
    reg [4:0] index;
    reg [12:0] left;
    reg [31:0] shift, crc;
    reg [7:0] residue;
    reg [3:0] mask;
    reg write;
    wire [7:0] op = shift[31:24];
    wire prepare = op[7:6]==0 && op[3:0]>=1 && op[3:0]<=4;
    assign owns = state != IDLE;
    assign clear = state==ARM || state==FAIL || state==GAP;
    assign select_n = !(state>=REQUEST && state<=CHECK);
    assign mosi = state==REQUEST && shift[31];
    assign commit = write || state==START;
    assign command = state==START ? 8'h40 : op;
    assign value = state==START ? {12'b0,mask} : shift[23:8];

    always @(posedge clk) begin
        write <= 0;
        if (reset) begin
            state <= ARM;
            sck <= 0;
            backup <= 0;
            fault <= 0;
            used <= 0;
            idle <= 0;
            phase <= 0;
            mask <= 0;
            left <= 0;
            index <= 0;
            shift <= 0;
            residue <= 0;
            crc <= 0;
        end else if (commit && rejected) begin
            state <= FAIL;
            sck <= 0;
        end else case (state)
            ARM: begin
                used <= strap;
                state <= strap ? GAP : IDLE;
            end
            GAP: begin
                idle <= idle+1'b1;
                if (&idle) begin
                    shift <= backup ? 32'h03008000 : 32'h03000000;
                    state <= REQUEST;
                    phase <= 0;
                    sck <= 0;
                    index <= 0;
                    residue <= 0;
                    crc <= 32'hffffffff;
                end
            end
            REQUEST, HEADER, SIZE, BODY, CHECK: begin
                phase <= phase+1'b1;
                if (&phase) begin
                    sck <= !sck;
                    if (!sck && state!=REQUEST) begin
                        shift <= {shift[30:0],miso};
                        if (state!=CHECK)
                            crc <= {crc[30:0],1'b0} ^ (crc[31]^miso ? 32'h04c11db7 : 0);
                        if (state==BODY)
                            residue <= {residue[6:0],1'b0} ^ (residue[7]^miso ? 8'h07 : 8'h00);
                    end
                    if (sck) begin
                        if (state==REQUEST) shift <= {shift[30:0],1'b0};
                        index <= index+1'b1;
                        if (&index) case (state)
                            REQUEST: state <= HEADER;
                            HEADER: state <= shift==32'h52560201 ? SIZE : FAIL;
                            SIZE: begin
                                left <= shift[12:0];
                                state <= shift>=2 && shift<=4096 ? BODY : FAIL;
                            end
                            BODY: begin
                                left <= left-1'b1;
                                if (residue!=0) state <= FAIL;
                                else if (left==1) begin
                                    mask <= shift[11:8];
                                    state <= shift[31:12]==20'h40000 && |shift[11:8] ? CHECK : FAIL;
                                end else if (prepare) write <= 1;
                                else state <= FAIL;
                            end
                            CHECK: state <= shift==crc ? START : FAIL;
                            default: state <= FAIL;
                        endcase
                    end
                end
            end
            FAIL: begin
                sck <= 0;
                idle <= 0;
                if (backup) begin fault <= 1; state <= IDLE; end
                else begin backup <= 1; state <= GAP; end
            end
            START: state <= IDLE;
            IDLE: state <= IDLE;
            default: state <= FAIL;
        endcase
    end
endmodule
