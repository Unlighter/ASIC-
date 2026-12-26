// One four-pin transaction engine. The two banks share a read mux;
// only the bank not being fetched can be written by the host.
`default_nettype none
module rivet_lane (
    input wire clk, reset, request,
    input wire [6:0] command,
    input wire [15:0] data,
    input wire [3:0] pins,
    output reg [15:0] reply,
    output reg [3:0] drive, enable,
    output reg running,
    output wire ready, failed
);
    reg [15:0] code [0:63];
    reg bank, staging, pending;
    reg [5:0] loaded;
    reg [3:0] od, next_od;
    reg [4:0] pc;
    reg [7:0] tx [0:3];
    reg [15:0] rx [0:3];
    reg [1:0] tw, tr, rw, rr;
    reg [2:0] nt, nr;
    reg [7:0] x, y, count, saved;
    reg [11:0] delay;
    reg [15:0] fuel;
    reg [8:0] age;
    reg [3:0] fault, snapshot;
    reg [4:0] fault_pc;
    reg [15:0] duration;
    reg [7:0] epoch;
    reg reserved;

    wire [15:0] ins = code[{bank,pc}];
    wire [3:0] op = ins[15:12];
    wire [1:0] pin = ins[11:10];
    wire match = pins[pin] == ins[9];
    wire idle = pc == 0;
    wire swap = pending && (!running || idle);
    wire abort_cmd = request && command == 4;
    wire inbound = request && command == 5 && nt < 4;
    wire outbound = request && command == 6 && ready;
    assign ready = nr != 0;
    assign failed = fault != 0;

    // Admission and retirement are the only points that touch a FIFO.
    wire admit = running && idle && !pending && op == 0 &&
                 (!ins[8] || nt != 0) && (!ins[9] || nr < 4);
    wire consume = admit && ins[8];
    wire issue = running && !idle && delay == 0 && fuel != 0;
    wire publish = issue && op == 11 && reserved && nr < 4;
    wire done = publish || (issue && op == 15);
    wire [4:0] sequential = pc + 1'b1;
    wire [3:0] mask = 4'b0001 << pin;
    wire serial_bit = ins[9] ? x[0] : x[7];
    wire [3:0] serial_value = serial_bit ? mask : 4'b0;

    wire [7:0] result_x, result_y;
    rivet_bytes alu(ins[11:9],ins[7:0],x,y,saved,pins,result_x,result_y);
    wire [7:0] condition = ins[8] ? y : x;

    // Read results describe state just before the request edge.
    always @* begin
        reply = 16'he001;
        case (command)
            0: reply = {running, pending, bank, staging, fault, 1'b0, nr, 1'b0, nt};
            1: reply = pending ? 16'he002 : 16'h5a01;
            2: reply = staging && loaded < 32 ? {10'b0,loaded} : 16'he003;
            3: reply = staging && loaded == 32 ? 16'h5a03 : 16'he004;
            4: reply = 16'h5a04;
            5: reply = nt < 4 ? 16'h5a05 : 16'he005;
            6: reply = ready ? rx[rr] : 16'he006;
            7: reply = {3'b0, fault_pc, snapshot, fault};
            8: reply = duration;
            9: reply = {epoch, 3'b0, pc};
            10: reply = {7'b0,age};
            12: reply = {saved,y};
            11: reply = {8'b0,enable,drive};
            default: reply = 16'he001;
        endcase
    end

    always @(posedge clk) begin
        if (reset || abort_cmd) begin
            pending <= 0;
            staging <= 0;
            loaded <= 0;
            next_od <= 0;
            bank <= 0;
            od <= 0;
            epoch <= 0;
        end else if (swap) begin
            bank <= !bank;
            od <= next_od;
            pending <= 0;
            epoch <= epoch + 1'b1;
        end else if (request) begin
            if (command == 1 && !pending) begin
                staging <= 1;
                loaded <= 0;
            end
            if (command == 2 && staging && loaded < 32) begin
                code[{!bank,loaded[4:0]}] <= data;
                loaded <= loaded + 1'b1;
            end
            if (command == 3 && staging && loaded == 32) begin
                next_od <= data[3:0];
                staging <= 0;
                pending <= 1;
            end
        end
    end

    always @(posedge clk) begin
        if (reset || abort_cmd) begin
            nt <= 0;
            nr <= 0;
            tw <= 0;
            tr <= 0;
            rw <= 0;
            rr <= 0;
        end else begin
            if (inbound) begin
                tx[tw] <= data[7:0];
                tw <= tw + 1'b1;
            end
            if (consume) tr <= tr + 1'b1;
            if (publish) begin
                rx[rw] <= {1'b0,epoch[6:0],y};
                rw <= rw + 1'b1;
            end
            if (outbound) rr <= rr + 1'b1;
            nt <= nt + {2'b0,inbound} - {2'b0,consume};
            nr <= nr + {2'b0,publish} - {2'b0,outbound};
        end
    end

    // All aborts take priority over normal instruction effects.
    reg [3:0] error;
    always @* begin
        error = 0;
        if (idle) begin
            if (op != 0) error = 1;
        end else if (fuel == 0) error = 2;
        else if (delay == 0) begin
            case (op)
                0: error = 1;
                3: if (!match && age >= ins[8:0]) error = 3;
                4: if (!match) error = 4;
                8: if (count == 0) error = 5;
                11: if (!reserved || nr >= 4) error = 6;
                14: if (match ? age >= {4'b0,ins[4:0]} :
                                age < {5'b0,ins[8:5]}) error = 7;
                default: error = 0;
            endcase
        end
    end

    always @(posedge clk) begin
        if (reset || abort_cmd || swap) begin
            running <= swap && !reset && !abort_cmd;
            pc <= 0;
            drive <= 0;
            enable <= 0;
            fault <= 0;
            snapshot <= 0;
            fault_pc <= 0;
            duration <= 0;
            delay <= 0;
            age <= 0;
            fuel <= 0;
            count <= 0;
            x <= 0;
            y <= 0;
            reserved <= 0;
            saved <= 0;
        end else if (running) begin
            if (error != 0) begin
                running <= 0;
                fault <= error;
                fault_pc <= pc;
                snapshot <= pins;
                drive <= 0;
                enable <= 0;
                duration <= ~fuel;
            end else if (idle) begin
                drive <= ins[3:0] & ~od;
                enable <= ins[7:4] & ~(od & ins[3:0]);
                if (admit) begin
                    reserved <= ins[9];
                    x <= ins[8] ? tx[tr] : 0;
                    y <= 0;
                    count <= 0;
                    age <= 0;
                    delay <= 0;
                    fuel <= 16'hffff;
                    pc <= 1;
                end
            end else begin
                fuel <= fuel - 1'b1;
                if (delay != 0) delay <= delay - 1'b1;
                else begin
                    pc <= sequential;
                    age <= 0;
                    case (op)
                        1: begin
                            drive <= ins[3:0] & ~od;
                            enable <= ins[7:4] & ~(od & ins[3:0]);
                            delay <= {8'b0,ins[11:8]};
                        end
                        2: delay <= ins[11:0];
                        3, 14: if ((op == 3) != match) begin
                            pc <= pc;
                            age <= age + 1'b1;
                        end
                        5: begin
                            drive <= (drive & ~mask) | (serial_value & ~od);
                            enable <= (enable & ~mask) | (mask & ~(od & serial_value));
                            x <= ins[9] ? {1'b0,x[7:1]} : {x[6:0],1'b0};
                            delay <= {3'b0,ins[8:0]};
                        end
                        6: begin
                            y <= ins[9] ? {pins[pin],y[7:1]} : {y[6:0],pins[pin]};
                            delay <= {3'b0,ins[8:0]};
                        end
                        7: count <= ins[7:0];
                        8: begin
                            count <= count - 1'b1;
                            if (count != 1) pc <= ins[4:0];
                        end
                        9: if (ins[8]) saved <= y;
                           else if (match) pc <= ins[4:0];
                        10: pc <= ins[4:0];
                        12: if (ins[8]) begin
                            drive[pin] <= ins[9] && !od[pin];
                            enable[pin] <= !(ins[9] && od[pin]);
                            delay <= {4'b0,ins[7:0]};
                        end else begin
                            x <= result_x;
                            y <= result_y;
                        end
                        13: if (condition[ins[7:5]] == ins[9]) pc <= ins[4:0];
                        default: begin end
                    endcase
                    if (done) begin
                        pc <= 0;
                        duration <= (~fuel) + 1'b1;
                    end
                end
            end
        end
    end
`ifdef FORMAL
    reg past_valid = 0;
    always @(posedge clk) begin
        past_valid <= 1;
        if (!past_valid) assume(reset);
        if (past_valid) begin
            assert(nt <= 4 && nr <= 4);
            assert((drive & od) == 0);
            assert(!pending || !staging);
            if (!running) assert(enable == 0);
            if (running && !idle && reserved) assert(nr < 4);
            if (publish) assert(error == 0 && reserved && nr < 4);
            if ($past(running && !idle && !reset && !abort_cmd)) begin
                assert(bank == $past(bank));
                if (running) assert(fuel < $past(fuel));
            end
            if ($past(running && error != 0 && !swap && !abort_cmd && !reset))
                assert(!running && failed && enable == 0);
        end
    end
`endif
endmodule

// A fold consumes one MSB of X. Eight folds append a byte to the
// accumulator, with the polynomial selected by the program.
module rivet_bytes (
    input wire [2:0] fn,
    input wire [7:0] imm, x, y, saved,
    input wire [3:0] pins,
    output wire [7:0] nx, ny
);
    assign nx = fn == 0 ? imm :
                fn == 4 ? y ^ imm :
                fn == 5 ? {x[6:0],1'b0} : x;
    assign ny = fn == 1 ? y ^ imm :
                fn == 2 ? y + imm :
                fn == 3 ? y & imm :
                fn == 5 ? {y[6:0],1'b0} ^ ((x[7] ^ y[7]) ? imm : 8'b0) :
                fn == 6 ? {y[3:0],pins} :
                fn == 7 ? saved ^ imm : y;
endmodule
