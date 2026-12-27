// Host SPI is sampled in the system clock domain. CS rising commits
// exactly 32 clocks with a zero CRC-8 residue. All other frames are inert.
`default_nettype none
module tt_um_unlighter_weave (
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
    reg [4:0] probe_meta, probe;
    always @(posedge clk) begin
        probe_meta <= reset ? 0 : ui_in[7:3];
        probe <= reset ? 0 : probe_meta;
    end

    wire [7:0] command = packet[31:24];
    wire [15:0] data = packet[23:8];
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
    wire stop = command == 8'h41 && group;
    wire flush = command == 8'h42 && active == 0;
    wire [15:0] answer = command[7:6]==0 ? reply[command[5:4]] :
                         launch || stop || flush ? {8'h5a,command} :
                         command == 8'h43 ? {full,handling,ready,active} : 16'he040;
    genvar n;
    generate for (n=0;n<4;n=n+1) begin: stations
        localparam PREV = (n+3)%4;
        localparam NEXT = (n+1)%4;
        wire [3:0] pads;
        assign uio_out[2*n+:2] = pads[1:0];
        assign drivers[2*n+:2] = pads[3:2];
        weave_slot inbox(
            clk,reset || (accept && flush),push[PREV],pop[n],
            outgoing[PREV],full[n],mail[n]
        );
        weave_station core(
            clk,reset,accept,command[7:4]==n,accept && launch && mask[n],
            accept && stop && mask[n],command,data,
            {marker[PREV],probe[4],probe[n],sync[2*n+:2]},mail[n],
            full[n],!full[NEXT],can_write[NEXT],can_launch[NEXT],
            stage[PREV],release_peer[PREV],patch[PREV],
            ready[n],can_write[n],can_launch[n],active[n],marker[n],handling[n],
            push[n],pop[n],stage[n],release_peer[n],patch[n],outgoing[n],pads,reply[n]
        );
    end endgenerate

    assign uio_oe = drivers & {8{rst_n && !reset}};
    assign uo_out = {bad_frame,|handling,|active,marker & {4{rst_n && !reset}},shifter[15]};
    wire _unused = &{1'b0, packet[7:0]};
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
