// Memory bounds are required when BODY actually consumes a bit.
// The address mux is free to evaluate to X outside the transaction.
reg [5:0] capacity;
always @* case(source)
    DEVICE: capacity = 18;
    CONFIG: capacity = 34;
    HID: capacity = 9;
    REPORT: capacity = 21;
    STATUS: capacity = 2;
    CURRENT, INPUT_REPORT, IDLE_RATE: capacity = 1;
    default: capacity = 0;
endcase
wire room = remaining != 0 && {1'b0,offset}+remaining <= {1'b0,capacity};
wire packet = (expect_pid == IN1 && tx_length == 1) ||
              (expect_pid == IN0 && stage == READ && tx_length <= remaining);
wire body = tx_phase == 4;
wire invariant = (stage != READ || room) &&
                 tx_length <= 8 && (tx_length == 0 || packet) &&
                 (tx_phase < 3 || !finish) &&
                 (tx_phase == 0 || tx_phase > 3 || index == 0) &&
                 (!body || index < tx_length);
reg induction;
always @(posedge clk) induction <= clear || invariant;
always @* begin
    if (induction) assert(invariant);
    if (invariant && body) begin
        assert(!finish);
        if (expect_pid == IN1) begin
            assert(index == 0 && octet == held_report);
        end else begin
            assert(expect_pid == IN0 && stage == READ);
            assert({1'b0,offset}+index < {1'b0,capacity});
            if (source == DEVICE) assert(pos < 18);
            if (source == CONFIG) assert(cfg_pos < 34 && cfg_pos == pos);
            if (source == REPORT) assert(pos < 21);
            if (source == HID) assert(cfg_pos >= 18 && cfg_pos < 27);
        end
    end
end
