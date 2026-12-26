`timescale 1ns/1ps
module router_tb;
    reg clk = 0;
    reg [55:0] inputs;
    wire [5:0] pc;
    wire [3:0] pads;
    wire [15:0] status;
    wire [7:0] inspect, payload;
    wire transfer, lane, send_byte;
    rivet_relay dut(clk,inputs[52],inputs[51],inputs[50:35],inputs[34:30],
        inputs[29:22],inputs[17:16],inputs[19:18],inputs[21:20],inputs[15:0],
        inputs[55:53],pc,pads,status,inspect,transfer,lane,send_byte,payload);
    wire [119:0] state = {dut.regs[7],dut.regs[6],dut.regs[5],dut.regs[4],
        dut.regs[3],dut.regs[2],dut.regs[1],dut.regs[0],dut.ir,dut.ticks,
        pc,dut.execute,dut.halted,dut.delay,pads};
    wire [154:0] actual = {transfer,lane,send_byte,payload,status,inspect,state};
    integer fd, n, cycle=0;
    reg [154:0] expected;
    reg [1023:0] path;
    integer capture = 0;
    initial begin
        if ($test$plusargs("sample")) begin
            capture = $fopen("build/router-samples.raw","wb");
            if (!capture) $fatal(1,"cannot write samples");
        end
        if (!$value$plusargs("vectors=%s",path)) path="build/router.txt";
        fd = $fopen(path,"r");
        if (!fd) $fatal(1,"cannot read vectors");
        while (!$feof(fd)) begin
            n = $fscanf(fd,"%h %h\n",inputs,expected);
            if (n != 2) $fatal(1,"invalid trace");
            #5 clk=1; #5 clk=0;
            cycle = cycle+1;
            if (capture) $fwrite(capture,"%c",{4'd0,pads});
            if (actual !== expected)
                $fatal(1,"cycle %0d got %h want %h",cycle,actual,expected);
        end
        $display("Compared %0d processor cycles",cycle);
        $finish;
    end
endmodule
