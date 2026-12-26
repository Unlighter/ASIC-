`timescale 1ns/1ps
module lane_tb;
    reg clk = 0, reset = 1, request = 0;
    reg [6:0] cmd = 0;
    reg [15:0] data = 0;
    reg [3:0] pins = 0;
    wire [3:0] drive, oe;
    wire [15:0] reply;
    wire running, ready, failed;
    rivet_lane lane(clk,reset,request,cmd,data,pins,reply,drive,oe,running,ready,failed);
    reg [7:0] bus;
    integer fd, rows = 0, scanned;
    reg [87:0] expected;
    reg [15:0] want_reply;
    wire [87:0] actual = {lane.epoch, lane.pc, lane.fault, drive, oe,
                         lane.nt,lane.nr, running, lane.duration, lane.x, lane.y, lane.saved,
                         lane.nr == 0 ? 16'd0 : lane.rx[lane.rr]};
    integer capture = 0;
    initial begin
        if ($test$plusargs("sample")) begin
            capture = $fopen("build/lane-samples.raw","wb");
            if (!capture) $fatal(1,"cannot write samples");
        end
        fd = $fopen("build/cycles.txt","r");
        if (!fd) $fatal(1,"no vectors");
        while (!$feof(fd)) begin
            scanned = $fscanf(fd,"%h %h %h %h %h %h\n",reset,bus,data,pins,expected,want_reply);
            if (scanned != 6) $fatal(1,"bad row");
            {request,cmd} = bus;
            #4;
            if (request && cmd >= 1 && cmd <= 6 && reply !== want_reply)
                $fatal(1,"cycle %d got %h want %h",rows+1,reply,want_reply);
            #1 clk = 1;
            #5 clk = 0;
            rows = rows + 1;
            if (failed !== (lane.fault != 0) || ready !== (lane.nr != 0))
                $fatal(1,"cycle %d got %h want %h",rows,{failed,ready},{lane.fault != 0,lane.nr != 0});
            if (capture) $fwrite(capture,"%c",{4'd0,drive});
            if (actual !== expected)
                $fatal(1,"cycle %d got %h want %h",rows,actual,expected);
        end
        $display("Compared %0d lane cycles",rows);
        $finish;
    end
endmodule
