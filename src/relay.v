// The third processor fetches from the leased Witness store. Fetch and
// execute alternate. A blocked queue operation stays in execute.
`default_nettype none
module rivet_relay (
    input wire clk, reset, host,
    input wire [15:0] word,
    input wire [4:0] probe,
    input wire [7:0] pins,
    input wire [1:0] busy, ready, failed,
    input wire [15:0] response,
    input wire [2:0] inspect,
    output reg [5:0] pc,
    output reg [3:0] pads,
    output wire [15:0] status,
    output wire [7:0] debug_byte,
    output wire transfer, lane, send_byte,
    output wire [7:0] payload
);
    reg [7:0] regs [0:7];
    reg [15:0] ir, ticks;
    reg [11:0] delay;
    reg execute, halted;
    wire [3:0] op = ir[15:12];
    wire [2:0] d = ir[11:9];
    wire [7:0] a = regs[d];
    wire [7:0] b = regs[ir[7:5]];
    wire [7:0] imm = ir[7:0];
    wire [7:0] inputs = {3'b0,probe};
    wire [7:0] flags = {2'b0,failed,ready,busy};
    wire [7:0] alu;
    rivet_register_op unit(ir[3:0],a,b,alu);

    assign lane = ir[8];
    assign send_byte = op == 13;
    assign payload = a;
    assign transfer = !reset && execute && !host && (op == 12 || send_byte);
    // A receive always returns an epoch with a zero MSB. A failed
    // request leaves the lane FIFOs intact and is safe to repeat.
    wire accepted = transfer && !response[15];
    wire stalled = ((op == 12 || send_byte) && !accepted) ||
                   (op == 14 && inputs[d] != ir[8]);
    assign debug_byte = regs[inspect];
    assign status = {halted,execute,execute && stalled,|delay,op,2'b0,pc};

    reg [7:0] sample;
    always @* begin
        case (ir[2:0])
            0: sample = inputs;
            1: sample = pins;
            2: sample = flags;
            3: sample = ticks[7:0];
            4: sample = ticks[15:8];
            5: sample = {4'b0,pads};
            default: sample = 0;
        endcase
    end

    wire [5:0] target = ir[5:0];
    wire take = (op == 8 && (ir[8] || a == 0)) ||
                (op == 9 && a != 0) || (op == 10 && a != 1) ||
                (op == 11 && a[ir[8:6]]);
    wire [3:0] level = ir[8] ? imm[7:4] : a[3:0];
    wire [3:0] masked = (pads & ~imm[3:0]) | (level & imm[3:0]);

    integer i;
    always @(posedge clk) begin
        if (reset) begin
            for (i=0;i<8;i=i+1) regs[i] <= 0;
            pc <= 0;
            pads <= 0;
            ir <= 0;
            ticks <= 0;
            delay <= 0;
            execute <= 0;
            halted <= 0;
        end else if (!halted) begin
            ticks <= ticks + 1'b1;
            if (delay != 0) delay <= delay - 1'b1;
            else if (!execute) begin
                ir <= word;
                execute <= 1;
            end else if (!stalled) begin
                execute <= 0;
                pc <= take ? target : pc + 1'b1;
                case (op)
                    0: if (ir[11:0] == 0) begin
                        halted <= 1;
                        pads <= 0;
                    end else delay <= ir[11:0];
                    1: regs[d] <= imm;
                    2: regs[d] <= a + imm;
                    3: regs[d] <= a ^ imm;
                    4: regs[d] <= a & imm;
                    5: regs[d] <= alu;
                    6: regs[d] <= sample;
                    7: pads <= masked;
                    10: regs[d] <= a - 1'b1;
                    12: regs[d] <= response[7:0];
                    15: regs[d] <= ir[8] ? {inputs[ir[2:0]],a[7:1]} :
                                           {a[6:0],inputs[ir[2:0]]};
                    default: begin end
                endcase
            end
        end
    end
endmodule

module rivet_register_op (
    input wire [3:0] fn,
    input wire [7:0] a, b,
    output reg [7:0] result
);
    always @* begin
        case (fn)
            0: result = b;
            1: result = a + b;
            2: result = a - b;
            3: result = a ^ b;
            4: result = a & b;
            5: result = a | b;
            6: result = {a[6:0],1'b0};
            7: result = {1'b0,a[7:1]};
            8: result = {a[3:0],a[7:4]};
            9: result = {7'b0,a < b};
            10: result = {7'b0,a == b};
            11: result = {a[6:0],a[7]};
            12: result = {a[0],a[7:1]};
            13: result = {a[6:0],1'b0} ^ (a[7] ? b : 8'b0);
            14: result = {a[0],a[1],a[2],a[3],a[4],a[5],a[6],a[7]};
            15: result = ~a;
        endcase
    end
endmodule
