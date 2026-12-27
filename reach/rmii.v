// Synchronous RMII-style interface. The external PHY supplies clean
// frame-valid and dibits including preamble, SFD and FCS at 50 MHz.
`default_nettype none
module rivet_rmii (
    input wire clk, reset, valid, rx_error,
    input wire [1:0] rx,
    input wire [15:0] kind, filter, mask,
    input wire [10:0] position,
    input wire [7:0] size,
    input wire [15:0] row,
    input wire approve,
    input wire [7:0] publication,
    output wire [5:0] address,
    output wire [3:0] pads,
    output wire [15:0] status, field,
    output reg pending
);
    function [31:0] update;
        input [31:0] c;
        input [1:0] bits;
        reg [31:0] first;
        begin
            first = (c >> 1) ^ ((c[0] ^ bits[0]) ? 32'hedb88320 : 0);
            update = (first >> 1) ^ ((first[0] ^ bits[1]) ? 32'hedb88320 : 0);
        end
    endfunction
    reg [31:0] crc, outgoing;
    reg [1:0] phase, sub;
    reg [5:0] shift, gap;
    reg [10:0] count;
    reg [15:0] observed, saved;
    reg [47:0] source, destination;
    reg [7:0] number, hits, tag;
    reg previous, invalid, type_ok, queued, sending;
    reg [3:0] reason;
    wire [7:0] octet = {rx,shift};
    wire eligible = !invalid && phase == 0 && count >= 72 && count <= 1526 &&
                    crc == 32'hdebb20e3 && type_ok &&
                    position < count-11'd13 && ~|((observed ^ filter) & mask);
    assign field = saved;
    assign status = {hits,reason,pending,queued,sending,|gap};
    wire [7:0] index = number-8;
    assign address = index[6:1];
    wire [7:0] body = index[0] ? row[7:0] : row[15:8];
    wire [7:0] byte_out = number < 7 ? 8'h55 : number == 7 ? 8'hd5 :
                          index < 6 ? destination[47:40] :
                          index == 14 ? saved[15:8] : index == 15 ? saved[7:0] :
                          index == 16 ? tag : body;
    wire check = number >= 8 && index >= size;
    wire [1:0] pair = check ? ~outgoing[1:0] : byte_out[{sub,1'b0} +: 2];
    wire [31:0] next_rx = update(crc,rx);
    wire [31:0] next_tx = update(outgoing,pair);
    assign pads = {pending,sending,sending ? pair : 2'b0};

    always @(posedge clk) begin
        if (reset) begin
            crc <= ~32'd0;
            phase <= 0;
            shift <= 0;
            count <= 0;
            previous <= 0;
            invalid <= 0;
            type_ok <= 1;
            observed <= 0;
            source <= 0;
            pending <= 0;
            queued <= 0;
            sending <= 0;
            destination <= 0;
            saved <= 0;
            tag <= 0;
            gap <= 0;
            hits <= 0;
            reason <= 0;
            number <= 0;
            sub <= 0;
            outgoing <= ~32'd0;
        end else begin
            previous <= valid;
            if (valid) begin
                // One outstanding response. A new carrier closes a policy
                // window immediately. A busy transmitter keeps its own data.
                pending <= 0;
                queued <= 0;
                if (rx_error || sending) invalid <= 1;
                shift <= {rx,shift[5:2]};
                phase <= phase + 1'b1;
                if (count >= 8) crc <= next_rx;
                if (phase == 3) begin
                    if (count < 7 && octet != 8'h55) invalid <= 1;
                    if (count == 7 && octet != 8'hd5) invalid <= 1;
                    if (count >= 14 && count < 20) source <= {source[39:0],octet};
                    if ((count == 20 && octet != kind[15:8]) ||
                        (count == 21 && octet != kind[7:0])) type_ok <= 0;
                    if (count >= 8 && count-11'd8 == position) observed[15:8] <= octet;
                    if (count >= 9 && count-11'd9 == position) observed[7:0] <= octet;
                    if (count < 1527) count <= count + 1'b1;
                end
            end else if (previous) begin
                phase <= 0;
                count <= 0;
                crc <= ~32'd0;
                invalid <= 0;
                type_ok <= 1;
                reason <= invalid || phase != 0 ? 2 : crc != 32'hdebb20e3 ? 3 :
                          !eligible ? 4 : 5;
                if (eligible && !sending) begin
                    pending <= 1;
                    saved <= observed;
                    destination <= source;
                    gap <= 48;
                end
            end else if (gap != 0) begin
                gap <= gap - 1'b1;
                if (pending && approve) begin
                    pending <= 0;
                    queued <= 1;
                    tag <= publication;
                end
                if (gap == 1) begin
                    pending <= 0;
                    queued <= 0;
                    if (queued || (pending && approve)) begin
                        sending <= 1;
                        hits <= hits + 1'b1;
                        reason <= 1;
                        number <= 0;
                        sub <= 0;
                        outgoing <= ~32'd0;
                    end
                end
            end
            if (sending) begin
                sub <= sub + 1'b1;
                if (number >= 8)
                    outgoing <= check ? outgoing >> 2 : next_tx;
                if (sub == 3) begin
                    number <= number + 1'b1;
                    if (number >= 8 && index < 6) destination <= destination << 8;
                    if (check && index == size + 3) sending <= 0;
                end
            end
        end
    end
endmodule
