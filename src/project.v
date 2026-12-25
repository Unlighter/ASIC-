// Host SPI is sampled in the system clock domain. CS rising commits
// exactly 32 clocks with a zero CRC-8 residue. All other frames are inert.
`default_nettype none
module tt_um_unlighter_rivet (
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
    wire accept = finish && bits == 32 && crc == 0;
    wire [15:0] a_reply, b_reply;
    wire [7:0] oe;
    wire [1:0] busy, ready, failed;
    wire selected = packet[31];
    wire witness_req = packet[31:28] == 4'h2;
    wire [15:0] witness_reply;
    wire owns;
    wire [3:0] wave;
    reg [4:0] probe_meta, probe;
    always @(posedge clk) begin
        probe_meta <= reset ? 0 : ui_in[7:3];
        probe <= reset ? 0 : probe_meta;
    end
    rivet_witness observer (
        .clk(clk), .reset(reset), .request(accept && witness_req),
        .cmd(packet[27:24]), .data(packet[23:8]), .trigger(probe[4]),
        .sample(probe[3:0]), .reply(witness_reply), .owns(owns), .wave(wave)
    );
    wire feedback = crc[7] ^ mosi;

    always @(posedge clk) begin
        if (reset) begin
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
                response <= accept ? (witness_req ? witness_reply : selected ? b_reply : a_reply) : 16'he0ff;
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

    rivet_lane a (
        .clk(clk), .reset(reset), .request(accept && !selected),
        .command(packet[30:24]), .data(packet[23:8]), .pins(sync[3:0]),
        .reply(a_reply), .drive(uio_out[3:0]), .enable(oe[3:0]),
        .running(busy[0]), .ready(ready[0]), .failed(failed[0])
    );
    rivet_lane b (
        .clk(clk), .reset(reset), .request(accept && selected),
        .command(packet[30:24]), .data(packet[23:8]), .pins(sync[7:4]),
        .reply(b_reply), .drive(uio_out[7:4]), .enable(oe[7:4]),
        .running(busy[1]), .ready(ready[1]), .failed(failed[1])
    );
    assign uio_oe = oe & {8{rst_n && !reset}};
    assign uo_out = {bad_frame,failed,owns ? wave : {ready,busy},shifter[15]};
    wire _unused = &{1'b0,packet[7:0]};
endmodule
