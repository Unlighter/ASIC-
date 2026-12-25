`timescale 1ns/1ps
module window_tb;
    reg clk = 0, reset = 0, request = 0, trigger = 0;
    reg [3:0] cmd = 0, sample = 0;
    reg [15:0] data = 0;
    wire [15:0] reply;
    wire [3:0] wave;
    wire owns;
    rivet_witness dut(clk,reset,request,cmd,data,trigger,sample,reply,owns,wave);
    integer fd, n, split, mask, duration, fault, row, age, pair, i;
    integer windows = 0, clocks = 0;
    reg [3:0] want;
    reg [4:0] stimulus;

    task tick;
        begin
            #5 clk = 1;
            #5 clk = 0;
        end
    endtask

    initial begin
        fd = $fopen("build/windows.txt","r");
        if (!fd) $fatal(1,"no windows");
        reset = 1;
        tick;
        reset = 0;
        while (!$feof(fd)) begin
            if ($fscanf(fd,"%d %d %d %d %d %d %d %d\n",
                        n,split,mask,duration,fault,row,age,pair)!=8) $fatal(1,"header");
            request = 1;
            cmd = 0;
            tick;
            cmd = 1;
            for (i=0;i<n;i=i+1) begin
                if ($fscanf(fd,"%d ",data)!=1) $fatal(1,"word");
                #1;
                if (reply !== i[15:0]) $fatal(1,"wrong append result");
                tick;
            end
            cmd = 4;
            data = {mask[3:0],5'd0,split[6:0]};
            tick;
            request = 0;
            trigger = 0;
            tick;
            for (i=0;i<duration;i=i+1) begin
                if ($fscanf(fd,"%d %d\n",stimulus,want)!=2) $fatal(1,"sample");
                {trigger,sample} = stimulus;
                tick;
                if ({owns,wave} !== {1'b1,want})
                    $fatal(1,"window %0d clock %0d output %h want %h",windows,i,wave,want);
                clocks = clocks+1;
            end
            cmd = 6; #1;
            if (reply[14:9] !== {3'd0,fault[2:0]}) $fatal(1,"window %0d verdict", windows);
            cmd = 10; #1;
            if (reply !== (fault==0 ? 16'd1 : 16'd0)) $fatal(1,"window %0d count", windows);
            if (fault!=0) begin
                cmd = 7; #1;
                if (reply[15:8] !== row[7:0] || (fault==2 && reply[7:0] !== pair[7:0]))
                    $fatal(1,"window %0d first error",windows);
                cmd = 8; #1;
                if (reply !== age[15:0]) $fatal(1,"window %0d offset", windows);
            end
            windows = windows+1;
        end
        if (windows<1000) $fatal(1,"incomplete vectors");
        $display("Compared %0d windows, %0d sample clocks",windows,clocks);
        $finish;
    end
endmodule
