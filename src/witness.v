// A run represents 1..4096 consecutive samples of a four-bit bus.
// The same store can record a request, check it and play a response.
// A low separator is mandatory before every trigger, including the first.
`default_nettype none
module rivet_witness (
    input wire clk, reset, request,
    input wire [3:0] cmd,
    input wire [15:0] data,
    input wire trigger,
    input wire [3:0] sample,
    output reg [15:0] reply,
    output reg owns,
    output reg [3:0] wave
);
    localparam IDLE=3'd0, LOW=3'd1, ARMED=3'd2, RECORD=3'd3,
               CHECK=3'd4, BOUNDARY=3'd5, PLAY=3'd6, DRAIN=3'd7;
    localparam CAPTURE=2'd0, SEND=2'd1, RESPOND=2'd2;
    reg [2:0] phase;
    reg [1:0] mode;
    reg [15:0] runs [0:63];
    reg [6:0] size, split;
    reg [5:0] index;
    reg [11:0] age;
    reg [3:0] mask, level, seen, expected;
    reg [2:0] fault;
    reg [15:0] passes;
    reg repeat_en;

    wire idle = phase == IDLE;
    wire clear = request && cmd == 0;
    wire stop = request && cmd == 9;
    wire add = idle && size < 64 && fault != 1;
    wire can_send = idle && size != 0 && fault != 1;
    wire can_check = can_send && data[6:0] != 0 && data[6:0] <= size && |data[15:12];
    wire [6:0] next_index = {1'b0,index} + 1'b1;
    wire [5:0] address = idle ? data[5:0] : index;
    wire [15:0] row = runs[address];
    wire at_end = age == row[11:0];
    wire changed = sample != level || &age;
    wire mismatch = |((sample ^ row[15:12]) & mask);

    always @* begin
        reply = 16'he001;
        case (cmd)
            0: reply = 16'h5a20;
            1: reply = add ? {9'b0,size} : 16'he021;
            2: reply = idle ? 16'h5a22 : 16'he022;
            3: reply = can_send ? 16'h5a23 : 16'he023;
            4: reply = can_check ? 16'h5a24 : 16'he024;
            5: reply = idle && data < {9'b0,size} ? row : 16'he025;
            6: reply = {owns,phase,fault,mode,size};
            7: reply = {2'b0,index,expected,seen};
            8: reply = {4'b0,age};
            9: reply = 16'h5a29;
            10: reply = passes;
            default: reply = 16'he001;
        endcase
    end

    // Capture keeps the unfinished run outside RAM. Even a transition
    // every clock needs just one write port. Never replay a partial frame.
    wire flush = phase == RECORD && (!trigger || changed);
    wire append = request && cmd == 1 && add;
    always @(posedge clk)
        if (!reset && !clear && !stop && (flush || append))
            runs[size[5:0]] <= flush ? {level,age} : data;

    always @(posedge clk) begin
        if (reset || clear) begin
            phase <= IDLE;
            mode <= CAPTURE;
            owns <= 0;
            wave <= 0;
            fault <= 0;
            size <= 0;
            split <= 0;
            mask <= 0;
            index <= 0;
            age <= 0;
            level <= 0;
            seen <= 0;
            expected <= 0;
            repeat_en <= 0;
            passes <= 0;
        end else if (stop) begin
            phase <= IDLE;
            wave <= 0;
            if (phase == RECORD) size <= 0;
        end else begin
            wave <= 0;
            case (phase)
                IDLE: begin
                    if (append) size <= size + 1'b1;
                    if (request && (cmd == 2 || (cmd == 3 && can_send) ||
                                    (cmd == 4 && can_check))) begin
                        phase <= LOW;
                        owns <= cmd != 2;
                        mode <= cmd == 2 ? CAPTURE : cmd == 3 ? SEND : RESPOND;
                        if (cmd == 2) size <= 0;
                        split <= data[6:0];
                        mask <= data[15:12];
                        repeat_en <= data[7] && cmd != 2;
                        fault <= 0;
                        passes <= 0;
                        seen <= 0;
                        expected <= 0;
                        index <= 0;
                        age <= 0;
                    end
                end
                LOW: if (!trigger) phase <= ARMED;
                ARMED: if (trigger) begin
                    if (mode == CAPTURE) begin
                        level <= sample;
                        phase <= RECORD;
                    end else if (mode == SEND) begin
                        // Playback begins on the cycle after the trigger.
                        phase <= PLAY;
                    end else if (mismatch) begin
                        phase <= IDLE;
                        fault <= 2;
                        expected <= row[15:12];
                        seen <= sample;
                    end else begin
                        if (at_end) begin
                            if (split == 1) phase <= BOUNDARY;
                            else begin
                                phase <= CHECK;
                                index <= 1;
                            end
                        end else begin
                            phase <= CHECK;
                            age <= 1;
                        end
                    end
                end
                RECORD: if (flush) begin
                    size <= size + 1'b1;
                    if (!trigger) phase <= IDLE;
                    else if (size == 63) begin
                        phase <= IDLE;
                        fault <= 1;
                    end else begin
                        age <= 0;
                        level <= sample;
                    end
                end else age <= age + 1'b1;
                CHECK: begin
                    if (!trigger || mismatch) begin
                        fault <= !trigger ? 3 : 2;
                        expected <= row[15:12];
                        seen <= sample;
                        phase <= IDLE;
                    end else if (at_end) begin
                        age <= 0;
                        if (next_index == split) phase <= BOUNDARY;
                        else index <= index + 1'b1;
                    end else age <= age + 1'b1;
                end
                BOUNDARY: begin
                    // No output has been driven by the matcher. A request
                    // one clock too long must fail before the first reply.
                    if (trigger) begin
                        fault <= 4;
                        seen <= sample;
                        phase <= IDLE;
                    end else if (split == size) phase <= DRAIN;
                    else begin
                        index <= split[5:0];
                        phase <= PLAY;
                    end
                end
                PLAY: begin
                    wave <= row[15:12];
                    if (at_end) begin
                        age <= 0;
                        if (next_index == size) phase <= DRAIN;
                        else index <= index + 1'b1;
                    end else age <= age + 1'b1;
                end
                DRAIN: begin
                    passes <= passes + 1'b1;
                    index <= 0;
                    age <= 0;
                    phase <= repeat_en ? LOW : IDLE;
                end
            endcase
        end
    end

`ifdef FORMAL
    reg valid = 0;
    always @(posedge clk) begin
        valid <= 1;
        if (!valid) assume(reset);
        if (valid) begin
            assert(size <= 64);
            if (phase == RECORD) assert(size < 64);
            if (phase == PLAY || phase == CHECK) assert({1'b0,index} < size);
            if (phase == CHECK || phase == BOUNDARY) begin
                assert({1'b0,index} < split && split <= size);
                assert(mode == RESPOND);
            end
            if (fault != 0) assert(idle && wave == 0);
            if (wave != 0) assert(owns && $past(phase == PLAY));
            if ($past(phase == CHECK && (!trigger || mismatch))) assert(wave == 0 && idle);
            if ($past(phase == BOUNDARY && trigger)) assert(wave == 0 && idle);
            if ($past(phase == PLAY && !clear && !stop && !reset))
                assert(wave == $past(row[15:12]));
        end
    end
`endif
endmodule
