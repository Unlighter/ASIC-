// Digital Manchester, 40 MHz. Carrier brackets the frame. Reset phase
// on mid-cell edges, rejecting missing centers and adjacent transitions.
`default_nettype none
module rivet_fcs (
    input wire [31:0] crc,
    input wire bit_in,
    output wire [31:0] next_crc
);
    assign next_crc = (crc >> 1) ^ (crc[0] ^ bit_in ? 32'hedb88320 : 32'd0);
endmodule

module rivet_ethernet (
    input wire clk, reset, line, carrier, send,
    input wire [15:0] kind, filter, mask,
    input wire [10:0] position,
    input wire [7:0] size,
    input wire [15:0] row,
    output wire [5:0] address,
    output wire [3:0] pads,
    output wire [15:0] status, field
);
    reg previous, last, locked, boundary, malformed, match_type;
    reg [2:0] phase;
    wire transition = line != last;
    wire center = previous && transition && (locked ? phase >= 2 : phase == 1);
    reg [2:0] n;
    reg [10:0] count;
    reg [7:0] shift;
    reg [31:0] crc;
    reg [15:0] observed;
    reg [7:0] hits;
    reg [3:0] reason;
    reg [8:0] gap;
    reg queued, sending;
    reg [1:0] sub;
    reg [2:0] bit_no;
    reg [7:0] number;
    reg [31:0] outgoing;
    wire [31:0] checked, advanced;
    wire [7:0] octet = {line,shift[7:1]};
    wire [7:0] index = number - 8'd8;
    assign address = index[6:1];
    wire [7:0] body = index[0] ? row[7:0] : row[15:8];
    wire [7:0] preamble = number == 7 ? 8'hd5 : 8'h55;
    wire data = number < 8 ? preamble[bit_no] :
                index < size ? body[bit_no] : !outgoing[0];
    // The encoder and FCS consume the same bit for all four samples.
    reg held;
    wire symbol = sub == 0 ? data : held;
    rivet_fcs rx(crc,line,checked);
    rivet_fcs tx(outgoing,symbol,advanced);
    wire complete = locked && phase == 1 && n == 0 && count >= 72 && count <= 1526;
    wire accepted = complete && !malformed && crc == 32'hdebb20e3;
    wire hit = accepted && match_type && ((mask == 0) ||
               (position < count - 11'd13 && ~|((observed ^ filter) & mask)));
    assign field = observed;
    assign status = {hits,reason,previous,queued,sending,|gap};
    reg tx_en, tx_line;
    always @(posedge clk) begin
        if (reset) held <= 0;
        else if (sub == 0 && sending) held <= data;
        tx_en <= !reset && sending;
        tx_line <= !reset && sending && (symbol == sub[1]);
    end
    assign pads = {reason == 1,queued,tx_en,tx_line};

    always @(posedge clk) begin
        if (reset) begin
            previous <= 0;
            last <= 0;
            shift <= 0;
            sub <= 0;
            bit_no <= 0;
            number <= 0;
            outgoing <= ~32'b0;
            queued <= 0;
            sending <= 0;
            hits <= 0;
            reason <= 0;
            observed <= 0;
            gap <= 0;
            locked <= 0;
            boundary <= 0;
            phase <= 0;
            n <= 0;
            count <= 0;
            crc <= ~32'b0;
            malformed <= 0;
            match_type <= 1;
        end else begin
            previous <= carrier;
            if (send && !sending) queued <= 1;
            if (gap != 0) gap <= gap - 1'b1;
            if (carrier) begin
                gap <= 384;
                last <= line;
                if (previous) begin
                    phase <= phase + 1'b1;
                    if ((transition && phase == 0) || phase > 4 ||
                        (!locked && phase == 1 && !transition) ||
                        (boundary && phase == 2 && transition)) malformed <= 1;
                    if (locked && phase == 1 && transition) boundary <= 1;
                end
                if (center) begin
                    locked <= 1;
                    phase <= 0;
                    boundary <= 0;
                    n <= n + 1'b1;
                    shift <= octet;
                    if (count >= 8) crc <= checked;
                    if (n == 7) begin
                        if (count < 8 && octet != (count == 7 ? 8'hd5 : 8'h55))
                            malformed <= 1;
                        if ((count == 20 && octet != kind[15:8]) ||
                            (count == 21 && octet != kind[7:0])) match_type <= 0;
                        if (count >= 8 && count - 11'd8 == position) observed[15:8] <= octet;
                        if (count >= 9 && count - 11'd9 == position) observed[7:0] <= octet;
                        if (!(&count)) count <= count + 1'b1;
                    end
                end
            end else begin
                if (previous) begin
                    reason <= malformed ? 2 : !complete ? 3 : !accepted ? 4 : !hit ? 5 :
                              (queued || sending) ? 6 : 1;
                    if (hit && !queued && !sending) begin
                        hits <= hits + 1'b1;
                        queued <= 1;
                    end
                end
                locked <= 0;
                boundary <= 0;
                phase <= 0;
                n <= 0;
                count <= 0;
                crc <= ~32'b0;
                malformed <= 0;
                match_type <= 1;
            end
            if (queued && gap == 0 && !carrier && !sending) begin
                queued <= 0;
                sending <= 1;
                outgoing <= ~32'b0;
                number <= 0;
                bit_no <= 0;
                sub <= 0;
            end else if (sending) begin
                sub <= sub + 1'b1;
                if (sub == 3) begin
                    bit_no <= bit_no + 1'b1;
                    if (number >= 8)
                        outgoing <= index < size ? advanced : outgoing >> 1;
                    if (bit_no == 7) begin
                        number <= number + 1'b1;
                        if (number >= 8 && index == size + 8'd3) begin
                            sending <= 0;
                            gap <= 384;
                        end
                    end
                end
            end
        end
    end
endmodule
