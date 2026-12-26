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
    // The third port can lend the idle run store to the router or Ethernet
    // transmitter. Freeze its length and all writes for the whole lease.
    wire link_req = packet[31:28] == 4'h3;
    wire [15:0] value = packet[23:8];
    wire [3:0] cmd = packet[27:24];
    reg [1:0] mode;
    reg [15:0] vid, product, kind, filter, mask;
    reg [10:0] position;
    reg [7:0] size;
    wire usb = mode == 1;
    wire eth = mode == 2;
    wire relay = mode == 3;
    wire leased = eth || relay;
    wire [5:0] address, relay_pc;
    wire [3:0] relay_pads;
    wire [15:0] relay_status;
    wire [7:0] relay_debug, payload;
    wire transfer, dest, send_byte;
    // The host takes priority even on release. No transfer can sneak
    // through on the edge that ends a lease or stops either lane.
    wire [6:0] lane_cmd = transfer ? (send_byte ? 7'd5 : 7'd6) : packet[30:24];
    wire [15:0] lane_data = transfer ? {8'b0,payload} : value;
    wire [3:0] usb_pads, eth_pads;
    wire [15:0] usb_status, eth_status, field;
    wire available = witness_reply[14:12] == 0 && witness_reply[11:9] != 1 &&
                     witness_reply[6:0] >= 30;
    wire select_ok = value == 0 || (mode == 0 && (value == 1 ||
                     (value == 2 && available) ||
                     (value == 3 && available && witness_reply[6:0] == 64)));
    wire issue = accept && link_req;
    reg [15:0] answer;
    always @* begin
        answer = 16'he030;
        case (cmd)
            0: if (select_ok) answer = 16'h5a30;
            1,2,3,4,5,6: if (mode == 0) answer = {12'h5a3,cmd};
            7: if (eth && !eth_status[1] && !eth_status[2]) answer = 16'h5a37;
            8: answer = relay ? relay_status : usb ? usb_status : eth ? eth_status : 16'd0;
            9: if (eth) answer = field;
               else if (relay) answer = {8'b0,relay_debug};
            10: answer = {6'd0,size,mode};
            default: answer = 16'he001;
        endcase
    end
    always @(posedge clk) begin
        if (reset) begin
            mode <= 0;
            vid <= 16'hffff;
            product <= 16'h0001;
            kind <= 16'h88b5;
            filter <= 0;
            mask <= 0;
            position <= 14;
            size <= 0;
        end else if (issue && cmd == 0 && select_ok) begin
            mode <= value[1:0];
            size <= value == 2 ? {witness_reply[6:0],1'b0} : 0;
        end else if (issue && mode == 0) begin
            case (cmd)
                1: vid <= value;
                2: product <= value;
                3: kind <= value;
                4: position <= value[10:0];
                5: filter <= value;
                6: mask <= value;
                default: mode <= mode;
            endcase
        end
    end
    rivet_usb device_port(clk,reset || !usb,probe[1:0],sync[7:0],
                          vid,product,usb_pads,usb_status);
    rivet_ethernet mac(clk,reset || !eth,probe[0],probe[1],
                       issue && cmd == 7 && eth,kind,filter,mask,position,
                       size,witness_reply,address,eth_pads,eth_status,field);
    rivet_relay router (
        .clk(clk), .reset(reset || !relay), .host(accept), .word(witness_reply),
        .probe(probe), .pins(sync[7:0]), .busy(busy), .ready(ready), .failed(failed),
        .response(dest ? b_reply : a_reply), .inspect(value[2:0]),
        .pc(relay_pc), .pads(relay_pads), .status(relay_status),
        .debug_byte(relay_debug), .transfer(transfer), .lane(dest),
        .send_byte(send_byte), .payload(payload)
    );
    rivet_witness observer (
        .clk(clk), .reset(reset), .request(accept && witness_req && !leased),
        .cmd(leased ? 4'd5 : link_req ? 4'd6 : cmd),
        .data(relay ? {10'b0,relay_pc} : eth ? {10'b0,address} : value), .trigger(probe[4]),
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
                response <= !accept ? 16'he0ff : link_req ? answer :
                            witness_req ? (leased ? 16'he030 : witness_reply) :
                            selected ? b_reply : a_reply;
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
        .clk(clk), .reset(reset), .request((accept && !selected) || (transfer && !dest)),
        .command(lane_cmd), .data(lane_data), .pins(sync[3:0]),
        .reply(a_reply), .drive(uio_out[3:0]), .enable(oe[3:0]),
        .running(busy[0]), .ready(ready[0]), .failed(failed[0])
    );
    rivet_lane b (
        .clk(clk), .reset(reset), .request((accept && selected) || (transfer && dest)),
        .command(lane_cmd), .data(lane_data), .pins(sync[7:4]),
        .reply(b_reply), .drive(uio_out[7:4]), .enable(oe[7:4]),
        .running(busy[1]), .ready(ready[1]), .failed(failed[1])
    );
    assign uio_oe = oe & {8{rst_n && !reset}};
    wire [3:0] port = relay ? relay_pads : usb ? usb_pads : eth ? eth_pads : owns ? wave : {ready,busy};
    assign uo_out = {bad_frame,failed,port & {4{rst_n && !reset}},shifter[15]};
    wire _unused = &{1'b0,packet[7:0]};
endmodule
