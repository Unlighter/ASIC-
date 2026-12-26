// One-step refinement monitor, inserted into rivet_relay in build/ only.
// State is read directly from the DUT. All decoding, ALU and control below
// depend on state and primary inputs only, never on a DUT next-state wire.
wire [63:0] file_now = {regs[7],regs[6],regs[5],regs[4],regs[3],regs[2],regs[1],regs[0]};
wire [7:0] left = file_now >> (8 * ir[11:9]);
wire [7:0] right = file_now >> (8 * ir[7:5]);
wire [7:0] sense = probe;
wire [3:0] code = ir >> 12;
wire packet_op = ir[15:13] == 6;
wire retry = packet_op ? (reset || host || response[15]) :
             (code == 14 && sense[ir[11:9]] != ir[8]);
wire launch = execute && packet_op && !host && !reset;
wire [15:0] view = {halted,execute,retry && execute,delay != 0,ir[15:12],2'd0,pc};

function [7:0] combine;
    input [3:0] kind;
    input [7:0] x,y;
    integer j;
    begin
        case (kind)
            0: combine = y;
            1: combine = y+x;
            2: combine = x+(~y)+1;
            3: combine = x^y;
            4: combine = x&y;
            5: combine = x|y;
            6: combine = x*2;
            7: combine = x/2;
            8: combine = (x<<4)|(x>>4);
            9: combine = y>x;
            10: combine = (x^y)==0;
            11: combine = (x<<1)|(x>>7);
            12: combine = (x>>1)|(x<<7);
            13: combine = (x<<1) ^ ((x>=128) ? y : 0);
            14: for (j=0; j<8; j=j+1) combine[7-j]=x[j];
            15: combine = x^255;
        endcase
    end
endfunction

reg [63:0] file_next;
reg [15:0] next_ir, next_ticks;
reg [5:0] next_pc;
reg next_exec, next_halt;
reg [11:0] next_delay;
reg [3:0] next_pads;
reg [7:0] value;
integer k;
always @* begin
    file_next = file_now;
    next_ir = ir;
    next_ticks = ticks + !halted;
    next_pc = pc;
    next_exec = execute;
    next_halt = halted;
    next_delay = delay;
    next_pads = pads;
    value = left;
    if (reset) begin
        file_next = 0;
        next_ir = 0;
        next_ticks = 0;
        next_pc = 0;
        next_exec = 0;
        next_halt = 0;
        next_delay = 0;
        next_pads = 0;
    end else if (!halted && delay > 0) next_delay = delay-1;
    else if (!halted && !execute) begin
        next_ir = word;
        next_exec = 1;
    end else if (!halted && !retry) begin
        next_exec = 0;
        next_pc = pc+1;
        case (code)
            0: begin
                next_delay = ir;
                if (ir == 0) begin
                    next_halt = 1;
                    next_pads = 0;
                end
            end
            1: value = ir;
            2: value = left + ir;
            3: value = left ^ ir;
            4: value = left & ir;
            5: value = combine(ir[3:0],left,right);
            6: case (ir[2:0])
                0: value = probe;
                1: value = pins;
                2: value = failed*16 + ready*4 + busy;
                3: value = ticks;
                4: value = ticks >> 8;
                5: value = pads;
                default: value = 0;
            endcase
            7: for (k=0;k<4;k=k+1)
                   if (ir[k]) next_pads[k] = ir[8] ? ir[k+4] : left[k];
            8: if (!left || ir[8]) next_pc = ir;
            9: if (|left) next_pc = ir;
            10: begin
                value = left+255;
                if (value) next_pc = ir;
            end
            11: if (left & (8'd1 << ir[8:6])) next_pc = ir;
            12: value = response;
            15: value = ir[8] ? (left>>1)|(sense[ir[2:0]] ? 128 : 0) :
                              (left<<1)|sense[ir[2:0]];
        endcase
        file_next[8*ir[11:9]+:8] = value;
    end
end

reg [119:0] predicted;
wire [119:0] current = {file_now,ir,ticks,pc,execute,halted,delay,pads};
always @(posedge clk) begin
    predicted <= {file_next,next_ir,next_ticks,next_pc,next_exec,next_halt,next_delay,next_pads};
end
always @* begin
    assert(current == predicted);
    assert(status == view);
    assert(debug_byte == file_now[inspect*8+:8]);
    assert(transfer == launch);
    assert(lane == ir[8] && payload == left && send_byte == (code == 13));
end
