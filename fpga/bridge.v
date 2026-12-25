// Board-neutral wrapper for a placement experiment. Supply real pin
// constraints and check electrical compatibility before programming a board.
`default_nettype none
module bridge (
    input wire clock, reset_n, mosi, sck, cs_n,
    output wire [7:0] status,
    inout wire [7:0] pins
);
    wire [7:0] data, oe;
    genvar i;
    generate
        for (i = 0; i < 8; i = i + 1) begin: pads
            assign pins[i] = oe[i] ? data[i] : 1'bz;
        end
    endgenerate
    tt_um_unlighter_rivet chip (
        .clk(clock), .rst_n(reset_n), .ena(1'b1),
        .ui_in({5'b0, cs_n, sck, mosi}), .uo_out(status),
        .uio_in(pins), .uio_out(data), .uio_oe(oe)
    );
endmodule
