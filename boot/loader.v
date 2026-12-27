// Board-side loader. Buffer the complete flash slot before asserting chip CS.
// SPI mode 0 on both ports. All outputs are synchronous to the 40 MHz clock.
`default_nettype none
module rivet_boot #(
    parameter [7:0] TARGET = 1,
    parameter integer AW = 12
)(
    input wire clk, reset, flash_out,
    output reg flash_select_n, flash_clk,
    output wire flash_in,
    output reg chip_select_n, chip_clk,
    output wire chip_in,
    output reg done, fault, backup
);
    localparam IDLE=0, COMMAND=1, MAGIC=2, COUNT=3, DATA=4, VERIFY=5,
               RETRY=6, PREFETCH=7, ASSERT_CS=8, TRANSFER=9, GAP=10, FINISHED=11;
    reg [3:0] state, divider;
    reg [4:0] at;
    reg [AW:0] count, length;
    reg [31:0] shift, crc;
    reg [7:0] inner;
    reg invalid;
    reg [31:0] buffer [0:(1<<AW)-1];
    reg [31:0] frame;
    wire [31:0] received = {shift[30:0],flash_out};
    wire [31:0] next_crc = {crc[30:0],1'b0} ^
        (crc[31] ^ flash_out ? 32'h04c11db7 : 32'h0);
    wire [7:0] next_inner = {inner[6:0],1'b0} ^
        (inner[7] ^ flash_out ? 8'h07 : 8'h0);
    assign flash_in = state == COMMAND && shift[31];
    assign chip_in = state == TRANSFER && shift[31];

    always @(posedge clk) begin
        frame <= buffer[count[AW-1:0]];
        if (!reset && state==DATA && divider==1 && !flash_clk && at==31)
            buffer[count[AW-1:0]] <= received;
        if (reset) begin
            state <= IDLE;
            flash_select_n <= 1;
            flash_clk <= 0;
            chip_select_n <= 1;
            chip_clk <= 0;
            backup <= 0;
            fault <= 0;
            done <= 0;
            divider <= 0;
            count <= 0;
            length <= 0;
            shift <= 0;
            at <= 0;
            crc <= 0;
            inner <= 0;
            invalid <= 0;
        end else case (state)
            IDLE: begin
                // Read normal slot at 0 or recovery slot at 32 KiB.
                shift <= backup ? 32'h03008000 : 32'h03000000;
                flash_select_n <= 0;
                at <= 0;
                crc <= 32'hffffffff;
                inner <= 0;
                invalid <= 0;
                count <= 0;
                divider <= 0;
                state <= COMMAND;
            end
            COMMAND,MAGIC,COUNT,DATA,VERIFY: begin
                divider <= divider+1'b1;
                if (divider==1) begin
                    divider <= 0;
                    flash_clk <= !flash_clk;
                    if (!flash_clk) begin
                        if (state!=COMMAND) shift <= received;
                        if (state==MAGIC || state==COUNT || state==DATA) crc <= next_crc;
                        if (state==DATA) inner <= next_inner;
                    end else begin
                        if (state==COMMAND) shift <= {shift[30:0],1'b0};
                        at <= at+1'b1;
                        if (at==31) case (state)
                            COMMAND: state <= MAGIC;
                            MAGIC: state <= shift=={16'h5256,TARGET,8'h01} ? COUNT : RETRY;
                            COUNT: begin
                                length <= shift[AW:0];
                                state <= shift==0 || shift>(1<<AW) ? RETRY : DATA;
                            end
                            DATA: begin
                                if (inner!=0) invalid <= 1;
                                inner <= 0;
                                count <= count+1'b1;
                                if (count+1'b1==length) state <= VERIFY;
                            end
                            VERIFY: begin
                                flash_select_n <= 1;
                                count <= 0;
                                state <= !invalid && shift==crc ? PREFETCH : RETRY;
                            end
                            default: state <= RETRY;
                        endcase
                    end
                end
            end
            RETRY: begin
                flash_select_n <= 1;
                divider <= divider+1'b1;
                if (divider==15) begin
                    if (backup) begin fault <= 1; state <= FINISHED; end
                    else begin backup <= 1; state <= IDLE; end
                end
            end
            PREFETCH: state <= ASSERT_CS;
            ASSERT_CS: begin
                chip_select_n <= 0;
                shift <= frame;
                at <= 0;
                divider <= 0;
                state <= TRANSFER;
            end
            TRANSFER: begin
                divider <= divider+1'b1;
                if (divider==4) begin
                    divider <= 0;
                    chip_clk <= !chip_clk;
                    if (chip_clk) begin
                        shift <= {shift[30:0],1'b0};
                        at <= at+1'b1;
                        if (at==31) state <= GAP;
                    end
                end
            end
            GAP: begin
                divider <= divider+1'b1;
                if (divider==4) chip_select_n <= 1;
                if (divider==15) begin
                    count <= count+1'b1;
                    if (count+1'b1==length) begin done <= 1; state <= FINISHED; end
                    else state <= PREFETCH;
                end
            end
            FINISHED: state <= FINISHED;
            default: begin fault <= 1; state <= FINISHED; end
        endcase
    end
endmodule
