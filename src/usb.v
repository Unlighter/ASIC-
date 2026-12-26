// Low-speed digital bus. J = {D+,D-} = 01. Use a 24 MHz system clock.
// CRC state includes received check bits, excludes SYNC, PID and stuff.
`default_nettype none
module rivet_usb_crc (
    input wire [15:0] data,
    input wire [4:0] token,
    input wire bit_in,
    output wire [15:0] data_next,
    output wire [4:0] token_next
);
    assign data_next = (data >> 1) ^ ((data[0] ^ bit_in) ? 16'ha001 : 16'h0);
    assign token_next = (token >> 1) ^ ((token[0] ^ bit_in) ? 5'h14 : 5'h0);
endmodule

module rivet_usb_rx (
    input wire clk, reset, muted,
    input wire [1:0] bus,
    output reg finish, valid,
    output reg [7:0] pid,
    output reg [63:0] payload,
    output reg [3:0] length
);
    reg [1:0] last;
    reg polarity, active, invalid;
    reg [3:0] phase;
    reg [2:0] ones, n;
    reg [1:0] zeros;
    reg [3:0] bytes;
    reg [6:0] shift;
    reg [15:0] crc;
    reg [4:0] crc5;
    wire [4:0] next5;
    wire [15:0] next16;
    wire decoded = bus[0] == polarity;
    wire [7:0] octet = {decoded,shift};
    rivet_usb_crc check(crc,crc5,decoded,next16,next5);
    wire good = (pid == 8'hd2 && bytes == 2) ||
                ((pid == 8'h2d || pid == 8'h69 || pid == 8'he1) &&
                 bytes == 4 && crc5 == 6) ||
                ((pid == 8'hc3 || pid == 8'h4b) && bytes >= 4 &&
                 bytes <= 12 && crc == 16'hb001);

    always @(posedge clk) begin
        last <= bus;
        finish <= 0;
        valid <= 0;
        if (reset || muted) begin
            // A partial first byte must never feed an unknown back into
            // invalid through a factored enable in the gate netlist.
            active <= 0;
            last <= 1;
            phase <= 0;
            polarity <= 1;
            invalid <= 0;
            shift <= 0;
            ones <= 0;
            n <= 0;
            zeros <= 0;
            bytes <= 0;
            length <= 0;
            payload <= 0;
            pid <= 0;
            crc <= 16'hffff;
            crc5 <= 31;
        end else if (!active) begin
            if (last == 1 && bus == 2) begin
                active <= 1;
                invalid <= 0;
                phase <= 7;
                polarity <= 1;
                n <= 0;
                bytes <= 0;
                ones <= 0;
                zeros <= 0;
                crc <= 16'hffff;
                crc5 <= 31;
                pid <= 0;
            end
        end else if (bus != last && (bus == 1 || bus == 2) && last != 0) begin
            // Recenter after each J/K edge. Stuffing bounds free run.
            phase <= 7;
        end else if (phase != 0) phase <= phase - 1'b1;
        else begin
            phase <= 15;
            if (bus == 0 && zeros < 2) zeros <= zeros + 1'b1;
            else if (zeros != 0 || bus == 3) begin
                active <= 0;
                finish <= 1;
                valid <= !invalid && n == 0 && ones != 6 &&
                         zeros == 2 && bus == 1 && good;
                length <= bytes - 4'd4;
            end else begin
                polarity <= bus[0];
                ones <= decoded ? ones + 1'b1 : 0;
                if (ones == 6) begin
                    if (decoded) invalid <= 1;
                end else begin
                    n <= n + 1'b1;
                    shift <= octet[7:1];
                    if (bytes >= 2) begin
                        crc <= next16;
                        crc5 <= next5;
                    end
                    if (n == 7) begin
                        if (bytes == 0 && octet != 8'h80) invalid <= 1;
                        if (bytes == 1) pid <= octet;
                        if (bytes >= 2 && bytes < 10) payload <= {octet,payload[63:8]};
                        if (bytes < 15) bytes <= bytes + 1'b1;
                    end
                end
            end
        end
    end
endmodule

module rivet_usb_tx (
    input wire clk, reset, start,
    input wire [7:0] pid, octet,
    input wire [3:0] length,
    output reg [3:0] index,
    output wire drive,
    output wire [1:0] pair
);
    localparam IDLE=0, TURN=1, SYNC=2, PID=3, BODY=4, CHECK=5, EOP=6, TAIL=7;
    reg [2:0] state;
    reg [4:0] timer;
    reg [3:0] n;
    reg [2:0] ones;
    reg [15:0] crc;
    reg j, se0;
    wire [15:0] next16;
    wire [4:0] unused5;
    wire stream = state == SYNC ? n == 7 :
                  state == PID ? pid[n[2:0]] :
                  state == BODY ? octet[n[2:0]] : !crc[0];
    wire stuff = ones == 6;
    rivet_usb_crc generate_crc(crc,5'd0,stream,next16,unused5);
    assign drive = state >= SYNC;
    assign pair = se0 ? 2'b00 : {!j,j};

    always @(posedge clk) begin
        if (reset) begin
            state <= IDLE;
            timer <= 0;
            n <= 0;
            ones <= 0;
            crc <= 16'hffff;
            index <= 0;
            se0 <= 0;
            j <= 1;
        end else if (state == IDLE) begin
            if (start) begin
                state <= TURN;
                timer <= 23;
                crc <= 16'hffff;
                index <= 0;
                ones <= 0;
                n <= 0;
            end
        end else if (timer != 0) timer <= timer - 1'b1;
        else begin
            timer <= 15;
            if (state == TURN) begin
                // First SYNC zero.
                j <= 0;
                n <= 1;
                state <= SYNC;
            end else if (state == TAIL) begin
                if (se0) begin
                    j <= 1;
                    se0 <= 0;
                end else state <= IDLE;
            end else if (stuff) begin
                j <= !j;
                ones <= 0;
            end else if (state == EOP) begin
                se0 <= 1;
                timer <= 31;
                state <= TAIL;
            end else begin
                if (!stream) j <= !j;
                ones <= stream ? ones + 1'b1 : 0;
                if (state == BODY) crc <= next16;
                if (state == CHECK) crc <= crc >> 1;
                if (n == (state == CHECK ? 15 : 7)) begin
                    n <= 0;
                    case (state)
                        SYNC: state <= PID;
                        PID: state <= pid[1:0] != 3 ? EOP : length == 0 ? CHECK : BODY;
                        BODY: begin
                            index <= index + 1'b1;
                            if (index + 1'b1 == length) state <= CHECK;
                        end
                        default: state <= EOP;
                    endcase
                end else n <= n + 1'b1;
            end
        end
    end
endmodule

// Endpoint zero serves descriptors in eight-byte packets. Nothing on a
// read path advances before ACK, including a pending address change.
module rivet_usb (
    input wire clk, reset,
    input wire [1:0] bus,
    input wire [7:0] report,
    input wire [15:0] vid, product,
    output wire [3:0] pads,
    output wire [15:0] status
);
    reg [6:0] low;
    always @(posedge clk)
        if (reset || bus != 0) low <= 0;
        else if (!low[6]) low <= low + 1'b1;
    wire clear = reset || low[6];
    wire finish, valid, drive;
    wire [1:0] pair;
    wire [7:0] pid;
    wire [63:0] setup;
    wire [3:0] length, index;
    rivet_usb_rx receiver(clk,clear,drive,bus,finish,valid,pid,setup,length);

    localparam NONE=0, DEVICE=1, CONFIG=2, HID=3, REPORT=4,
               STATUS=5, CURRENT=6, INPUT_REPORT=7, IDLE_RATE=8;
    localparam WAIT=0, READ=1, WRITE_STATUS=2, READ_STATUS=3, HALT=4;
    localparam SETUP=1, OUT=2, IN0=3, IN1=4;
    reg [2:0] stage, expect_pid;
    reg [3:0] source;
    reg [6:0] address;
    reg [7:0] pending_value, idle_rate, held_report, control_report;
    reg [1:0] action;
    reg configured, toggle, toggle1, frozen;
    reg [5:0] offset, remaining;
    reg [7:0] tx_pid;
    reg [3:0] tx_length;
    reg start;
    reg [3:0] rejected;
    assign pads = {configured,drive,pair};
    assign status = {rejected,stage,configured,drive,address};

    wire [15:0] request = setup[15:0];
    wire [15:0] value = setup[31:16];
    wire [15:0] selector = setup[47:32];
    wire [15:0] limit = setup[63:48];
    wire ep0 = setup[58:55] == 0;
    wire addressed = setup[54:48] == address;
    reg [3:0] object;
    reg [5:0] size;
    always @* begin
        object = NONE;
        size = 0;
        case (request)
            16'h0680: begin
                if (value == 16'h0100) begin object = DEVICE; size = 18; end
                if (value == 16'h0200) begin object = CONFIG; size = 34; end
            end
            16'h0681: begin
                if (value == 16'h2100) begin object = HID; size = 9; end
                if (value == 16'h2200) begin object = REPORT; size = 21; end
            end
            16'h0080,16'h0081,16'h0082:
                if (value == 0 && limit == 2) begin object = STATUS; size = 2; end
            16'h0880:
                if (value == 0 && limit == 1) begin object = CURRENT; size = 1; end
            16'h01a1:
                if (value == 256 && configured) begin object = INPUT_REPORT; size = 1; end
            16'h02a1:
                if (value == 0 && configured && limit == 1) begin object = IDLE_RATE; size = 1; end
            default: object = NONE;
        endcase
    end

    // One vendor-defined HID input byte. No string references.
    wire [143:0] device_desc = {48'h010000000100,product,vid,64'h0800000001100112};
    localparam [271:0] CONFIG_DESC = {
        56'h0a000803810507, 72'h001522010001112109,
        72'h000000030100000409, 72'h198000010100220209};
    localparam [167:0] REPORT_DESC = {
        56'hc0028102090195, 56'h087500ff260015, 56'h01a10109ff0006};
    wire [5:0] pos = offset + {2'b0,index};
    wire [5:0] cfg_pos = source == HID ? pos + 6'd18 : pos;
    reg [7:0] octet;
    always @* begin
        case (source)
            DEVICE: octet = device_desc[{pos[4:0],3'b000} +: 8];
            CONFIG,HID: octet = CONFIG_DESC[{cfg_pos,3'b000} +: 8];
            REPORT: octet = REPORT_DESC[{pos[4:0],3'b000} +: 8];
            CURRENT: octet = {7'd0,configured};
            INPUT_REPORT: octet = control_report;
            IDLE_RATE: octet = idle_rate;
            default: octet = 0;
        endcase
        if (expect_pid == IN1) octet = held_report;
    end
    rivet_usb_tx transmitter(clk,clear,start,tx_pid,octet,tx_length,index,drive,pair);

    always @(posedge clk) begin
        start <= 0;
        if (clear) begin
            expect_pid <= 0;
            stage <= WAIT;
            tx_pid <= 0;
            tx_length <= 0;
            action <= 0;
            source <= NONE;
            toggle <= 0;
            pending_value <= 0;
            held_report <= 0;
            control_report <= 0;
            offset <= 0;
            remaining <= 0;
            address <= 0;
            configured <= 0;
            rejected <= 0;
            toggle1 <= 0;
            frozen <= 0;
            idle_rate <= 0;
        end else if (finish) begin
            expect_pid <= 0;
            tx_length <= 0;
            if (!valid) rejected <= rejected + 1'b1;
            else case (pid)
                8'h2d: if (addressed && ep0) expect_pid <= SETUP;
                8'he1: if (addressed && ep0) expect_pid <= OUT;
                8'hc3: if (expect_pid == SETUP && length == 8) begin
                    start <= 1;
                    tx_pid <= 8'hd2;
                    offset <= 0;
                    toggle <= 1;
                    stage <= HALT;
                    action <= 0;
                    pending_value <= value[7:0];
                    source <= object;
                    if (object != NONE && limit != 0 &&
                        (selector == 0 || (request == 16'h0082 && selector == 129))) begin
                        stage <= READ;
                        remaining <= limit < {10'd0,size} ? limit[5:0] : size;
                        if (object == INPUT_REPORT) control_report <= report;
                    end else if (limit == 0 && selector == 0) begin
                        if (request == 16'h0500 && value < 128 && !configured) begin
                            stage <= WRITE_STATUS;
                            action <= 1;
                        end else if (request == 16'h0900 && value < 2 && address != 0) begin
                            stage <= WRITE_STATUS;
                            action <= 2;
                        end else if (request == 16'h0a21 && value[7:0] == 0 && configured) begin
                            stage <= WRITE_STATUS;
                            action <= 3;
                            pending_value <= value[15:8];
                        end
                    end
                end
                8'h4b: if (expect_pid == OUT && length == 0) begin
                    start <= 1;
                    tx_pid <= stage == READ_STATUS || stage == READ ? 8'hd2 : 8'h1e;
                    if (stage == READ || stage == READ_STATUS) stage <= READ_STATUS;
                end
                8'h69: if (addressed) begin
                    start <= 1;
                    tx_pid <= 8'h1e;
                    if (ep0) begin
                        if (stage == WRITE_STATUS || stage == READ) begin
                            expect_pid <= IN0;
                            tx_pid <= toggle ? 8'h4b : 8'hc3;
                            if (stage == READ)
                                tx_length <= remaining > 8 ? 4'd8 : remaining[3:0];
                        end else if (stage != HALT) tx_pid <= 8'h5a;
                    end else if (setup[58:55] == 1 && configured) begin
                        expect_pid <= IN1;
                        tx_pid <= toggle1 ? 8'h4b : 8'hc3;
                        tx_length <= 1;
                        if (!frozen) held_report <= report;
                        frozen <= 1;
                    end
                end
                8'hd2: if (expect_pid == IN0) begin
                    if (stage == WRITE_STATUS) begin
                        stage <= WAIT;
                        case (action)
                            1: address <= pending_value[6:0];
                            2: begin
                                configured <= pending_value[0];
                                toggle1 <= 0;
                                frozen <= 0;
                            end
                            3: idle_rate <= pending_value;
                            default: action <= 0;
                        endcase
                    end else if (remaining <= 8) stage <= READ_STATUS;
                    else begin
                        remaining <= remaining - 6'd8;
                        offset <= offset + 6'd8;
                        toggle <= !toggle;
                    end
                end else if (expect_pid == IN1) begin
                    toggle1 <= !toggle1;
                    frozen <= 0;
                end
                default: expect_pid <= 0;
            endcase
        end
    end
endmodule
