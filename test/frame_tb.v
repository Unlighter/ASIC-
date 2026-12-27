// Drive the digital Ethernet block with one two-bit sample per clock.
`timescale 1ns/1ps
module frame_tb;
    reg clk=0, reset=1;
    reg [1:0] sample=0;
    reg [15:0] filter, mask;
    reg [10:0] position;
    wire [5:0] address;
    wire [3:0] pads;
    wire [15:0] status, field;
    reg [15:0] rows [0:63];
    integer fd, i, v;
    rivet_ethernet dut(clk,reset,sample[0],sample[1],1'b0,
        16'h88b5,filter,mask,position,8'd60,rows[address],address,pads,status,field);
    initial begin
        for (i=0;i<64;i=i+1) rows[i]=0;
        rows[0]=16'h0200;
        rows[2]=1;
        rows[3]=16'h0200;
        rows[5]=2;
        rows[6]=16'h88b5;
        for (i=0;i<23;i=i+1) rows[i+7]=16'h0202*i+1;
        fd=$fopen("input.raw","rb");
        if (!fd || !$value$plusargs("mask=%d",mask) ||
            !$value$plusargs("filter=%d",filter) ||
            !$value$plusargs("position=%d",position)) $fatal;
        repeat (2) begin #12.5 clk=1; #12.5 clk=0; end
        reset=0;
        v=$fgetc(fd);
        while (v>=0) begin
            sample=v;
            #12.5 clk=1; #12.5 clk=0;
            $display("%d %d %d %d %d %d %d %d %d %d %d",sample[0],sample[1],
                     pads[2],pads[1],pads[0],status[7:4],dut.crc,field,dut.gap,dut.count,dut.malformed);
            v=$fgetc(fd);
        end
        $fclose(fd);
    end
endmodule
