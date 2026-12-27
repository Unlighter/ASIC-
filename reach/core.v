// Reach uses the Relay data path and a synchronous 1024 by 32 instruction
// store. Each fetch is followed by a commit or a wait for a handshake.
`default_nettype none
module rivet_bank (
    input wire clk, write,
    input wire [7:0] address,
    input wire [31:0] data,
    output wire [31:0] result
);
`ifdef REACH_IHP
    RM_IHPSG13_1P_256x32_c2_bm_bist mem(
        .A_CLK(clk), .A_MEN(1'b1), .A_WEN(write), .A_REN(!write),
        .A_ADDR(address), .A_DIN(data), .A_DOUT(result), .A_BM(32'hffffffff),
        .A_DLY(1'b1), .A_BIST_CLK(1'b0), .A_BIST_EN(1'b0),
        .A_BIST_MEN(1'b0), .A_BIST_WEN(1'b0), .A_BIST_REN(1'b0),
        .A_BIST_ADDR(8'b0), .A_BIST_DIN(32'b0), .A_BIST_BM(32'b0));
`else
    reg [31:0] ram [0:255];
    reg [31:0] q;
    always @(posedge clk) begin
        if (write) ram[address] <= data;
        else q <= ram[address];
    end
    assign result = q;
`endif
endmodule

module rivet_reach (
    input wire clk, reset, host, command, legacy,
    input wire [3:0] cmd,
    input wire [15:0] data,
    output reg [15:0] reply,
    input wire [4:0] probe,
    input wire [7:0] pins,
    input wire [5:0] flags,
    input wire [15:0] response, field,
    input wire pending, configured,
    output wire transfer, lane, send_byte, approve,
    output wire [7:0] payload,
    output reg [7:0] publication,
    output reg [3:0] pads,
    output reg [2:0] options,
    output reg active
);
    reg [10:0] count;
    reg [15:0] low;
    reg half, execute, fault, halted;
    reg [9:0] pc;
    reg [11:0] delay;
    reg [15:0] ticks;
    reg [7:0] regs [0:7];
    wire [31:0] words [0:3];
    wire [31:0] ins = words[pc[9:8]];
    wire [3:0] op = ins[15:12];
    wire [2:0] d = ins[11:9];
    wire [7:0] x = regs[d];
    wire [7:0] y = regs[ins[7:5]];
    wire [7:0] imm = ins[7:0];
    wire [7:0] alu;
    wire [7:0] p = {3'b0,probe};
    rivet_register_op compute(ins[3:0],x,y,alu);
    wire legal = {1'b0,pc} < count;
    wire commit = active && execute && legal && !reset;
    wire [5:0] ext = ins[31:26];
    assign lane = ins[8];
    assign send_byte = op == 13;
    assign payload = x;
    assign transfer = commit && !host && ext == 0 && (op == 12 || send_byte);
    assign approve = commit && !host && ext == 2 && pending && x != 0;
    wire blocked = ext == 0 && (((op == 12 || op == 13) && (host || response[15])) ||
                               (op == 14 && p[d] != ins[8]));
    wire take = (op == 8 && (ins[8] || x == 0)) || (op == 9 && x != 0) ||
                (op == 10 && x != 1) || (op == 11 && x[ins[8:6]]);
    wire [3:0] level = ins[8] ? ins[7:4] : x[3:0];
    reg [7:0] sample;
    always @* begin
        case (ins[3:0])
            0: sample = p;
            1: sample = pins;
            2: sample = {2'b0,flags};
            3: sample = ticks[7:0];
            4: sample = ticks[15:8];
            5: sample = {4'b0,pads};
            6: sample = field[15:8];
            7: sample = field[7:0];
            8: sample = {6'b0,configured,pending};
            default: sample = 0;
        endcase
    end

    // An incomplete pair is never addressable. Stop before replacing an
    // image. The selection guard excludes the legacy Relay queue master.
    always @* begin
        reply = 16'he040;
        case (cmd)
            0: if (!active) reply = 16'h5a40;
            1: if (!active && !half && !count[10]) reply = 16'h5a41;
            2: if (!active && half && !count[10]) reply = 16'h5a42;
            3: if (!active && !legacy && !half && data < {5'd0,count}) reply = 16'h5a43;
            4: reply = 16'h5a44;
            5: reply = {active,halted,fault,half,execute,blocked && execute,pc};
            6: reply = {5'd0,count};
            7: if (!active && !legacy && data <= 7) reply = 16'h5a47;
            8: reply = {publication,regs[data[2:0]]};
            default: reply = 16'he001;
        endcase
    end
    wire accepted = command && reply[15:8] == 8'h5a && !reset;
    wire write = accepted && cmd == 2;
    wire [7:0] address = active ? pc[7:0] : count[7:0];
    genvar bank;
    generate for (bank=0; bank<4; bank=bank+1) begin: banks
        rivet_bank store(clk,write && count[9:8] == bank,address,{data,low},words[bank]);
    end endgenerate

    integer i;
    always @(posedge clk) begin
        if (reset) begin
            count <= 0;
            low <= 0;
            half <= 0;
            options <= 0;
        end else if (accepted) begin
            case (cmd)
                0: begin count <= 0; half <= 0; end
                1: begin low <= data; half <= 1; end
                2: begin count <= count + 1'b1; half <= 0; end
                7: options <= data[2:0];
                default: begin end
            endcase
        end
        if (reset || (accepted && (cmd == 3 || cmd == 4 || cmd == 0))) begin
            active <= !reset && cmd == 3;
            pc <= reset ? 0 : data[9:0];
            for (i=0;i<8;i=i+1) regs[i] <= 0;
            pads <= 0;
            publication <= 0;
            ticks <= 0;
            execute <= 0;
            halted <= 0;
            fault <= 0;
            delay <= 0;
        end else if (active && !halted && !fault) begin
            ticks <= ticks + 1'b1;
            if (!legal) begin fault <= 1; pads <= 0; end
            else if (delay != 0) delay <= delay - 1'b1;
            else if (!execute) execute <= 1;
            else if (!blocked) begin
                execute <= 0;
                pc <= ext == 0 && take ? ins[25:16] : pc + 1'b1;
                if (ext == 1) publication <= x;
                else if (ext == 2) begin end
                else if (ext != 0) begin fault <= 1; pads <= 0; end
                else case (op)
                    0: if (ins[11:0]==0) begin halted <= 1; pads <= 0; end
                       else delay <= ins[11:0];
                    1: regs[d] <= imm;
                    2: regs[d] <= x + imm;
                    3: regs[d] <= x ^ imm;
                    4: regs[d] <= x & imm;
                    5: regs[d] <= alu;
                    6: regs[d] <= sample;
                    7: pads <= (pads & ~imm[3:0]) | (level & imm[3:0]);
                    10: regs[d] <= x - 1'b1;
                    12: regs[d] <= response[7:0];
                    15: regs[d] <= ins[8] ? {p[ins[2:0]],x[7:1]} : {x[6:0],p[ins[2:0]]};
                    default: begin end
                endcase
            end
        end
    end
endmodule
