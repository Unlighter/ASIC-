// An independent stream scoreboard. Only completed transfers count.
// response[15] is the lane's failure indication, including empty/full.
wire rx_event = transfer && !send_byte && !response[15];
wire tx_event = transfer &&  send_byte && !response[15];
reg [1:0] received;
reg [7:0] first, second, check_byte, good_count, bad_count;
reg owed;
wire valid_record = (first ^ second) == check_byte;

always @(posedge clk) begin
    if (reset) begin
        received <= 0;
        owed <= 0;
        first <= 0;
        second <= 0;
        check_byte <= 0;
        good_count <= 0;
        bad_count <= 0;
    end else if (rx_event) begin
        case (received)
            0: begin first <= response[7:0]; received <= 1; end
            1: begin second <= response[7:0]; received <= 2; end
            2: begin
                check_byte <= response[7:0];
                received <= 0;
                owed <= (first ^ second) == response[7:0];
                if ((first ^ second) != response[7:0])
                    bad_count <= bad_count+1;
            end
        endcase
    end else if (tx_event) begin
        owed <= 0;
        good_count <= good_count+1;
    end
end

// The proof relates instruction boundaries to an abstract queue of
// capacity one. A blocked send cannot consume another input record.
wire [7:0] sum = first + second;
wire computing = pc>=3 && pc<=5;
wire good_path = pc>=6 && pc<=10;
wire invalid_path = pc>=11;
wire invariant =
    !halted && delay==0 && pc<13 && (!execute || ir==rom(pc)) &&
    received == (pc==1 ? 1 : pc==2 ? 2 : 0) &&
    (owed == ((computing && valid_record) || pc==6 || pc==7)) &&
    (!good_path || valid_record) && (!invalid_path || !valid_record) &&
    (!(pc>=1 && pc<=6) || regs[0]==first) &&
    (!(pc>=2 && pc<=6) || regs[1]==second) &&
    (pc!=3 || regs[2]==check_byte) &&
    (pc!=4 || regs[2]==(check_byte ^ first)) &&
    (pc!=5 || regs[2]==(check_byte ^ first ^ second)) &&
    (pc!=7 || regs[0]==sum) &&
    regs[3]==good_count-{{7{1'b0}},pc==8} &&
    regs[4]==bad_count-{{7{1'b0}},pc==11 || (computing && !valid_record)} &&
    pads==good_count[3:0]-{3'b0,pc==8 || pc==9};

// Rank counts clocks left to a successful send when B will accept.
// It strictly decreases while a reply is owed, except on a refused
// execution at PC 7. Host priority may defer the transfer indefinitely.
wire [4:0] rank = 16 - 2*pc - execute;
reg base, obligation;
reg [4:0] previous_rank;
always @(posedge clk) begin
    base <= reset || invariant;
    obligation <= invariant && !reset && owed && !(pc==7 && execute);
    previous_rank <= rank;
end

always @* begin
    assume(word == rom(pc));
    assert(!base || invariant);
    assert(!obligation || (owed && rank < previous_rank));
    if (invariant) begin
        assert(!transfer || (!reset && !host && lane==send_byte));
        assert(!rx_event || !owed);
        assert(!tx_event || (owed && payload==sum));
        assert(!owed || (rank>0 && rank<=10));
        if (owed && rank==1 && !reset && !host && !response[15])
            assert(tx_event);
        if (!reset && !host && execute && pc<3)
            assert(transfer && !lane && !send_byte);
    end
end
