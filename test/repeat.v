`timescale 1ns/1ps
module repeat_tb;
    reg clk = 0;
    integer i;
`ifdef USB
    localparam O=20, I=43;
    reg [I-1:0] stim = {1'b1,42'b0};
    wire [O-1:0] actual;
    rivet_usb device(clk,stim[42],stim[41:40],stim[39:32],stim[31:16],stim[15:0],
                     actual[19:16],actual[15:0]);
`else
    localparam O=42, I=87;
    reg [I-1:0] stim = {1'b1,86'b0};
    wire [O-1:0] actual;
    rivet_ethernet device(clk,stim[86],stim[85],stim[84],stim[83],stim[82:67],stim[66:51],
                          stim[50:35],stim[34:24],stim[23:16],stim[15:0],actual[41:36],
                          actual[35:32],actual[31:16],actual[15:0]);
`endif
`ifndef USB
    // The integrated store stays frozen. At the standalone MAC boundary
    // stress the stronger per-bit hold guarantee with an unstable word.
    task edge_tick;
        begin #5 clk=1; #5 clk=0; end
    endtask
    task changing_input;
        integer sample_no;
        reg value, want;
        begin
            stim = {1'b1,86'b0};
            edge_tick;
            stim = 0;
            stim[23:16] = 60;
            stim[83] = 1;
            edge_tick;
            stim[83] = 0;
            edge_tick;
            repeat (256) edge_tick; // preamble and SFD
            for (sample_no=0;sample_no<1920;sample_no=sample_no+1) begin
                value = sample_no[2] ^ sample_no[5];
                stim[15:0] = {16{sample_no[1:0] == 0 ? value : !value}};
                edge_tick;
                want = value == sample_no[1];
                if (actual[33:32] !== {1'b1,want})
                    $fatal(1,"cycle %0d got %h want %h",`ROWS+260+sample_no,
                           actual[33:32],{1'b1,want});
            end
        end
    endtask
`endif
    reg [O+I-1:0] samples [0:`ROWS-1];
    reg [O-1:0] expected;
    initial begin
`ifdef USB
        $readmemb("build/usb.mem",samples);
`else
        $readmemb("build/mac.mem",samples);
`endif
        repeat (3) begin #5 clk=1; #5 clk=0; end
        for(i=0;i<`ROWS;i=i+1) begin
            {stim,expected}=samples[i];
            #5 clk=1; #5 clk=0;
            if(actual!==expected)
                $fatal(1,"cycle %0d got %h want %h",i+1,actual,expected);
        end
`ifndef USB
        changing_input;
`endif
        $display("Compared %0d port cycles",i);
        $finish;
    end
endmodule
