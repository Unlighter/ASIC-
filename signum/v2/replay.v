/*
 * Copyright (c) 2026 Aditya Bhoj
 * SPDX-License-Identifier: Apache-2.0
 *
 * Signum - Host-driven pin replay fixture.
 */

// Compare the browser and RTL over pins only. Issue real mode-0 SPI commands
// and sample after each system clock, starting at the group launch edge.
`timescale 1ns/1ps
module replay;
    reg clk=0, rst_n=0;
    reg [7:0] ui=4, pins=0;
    wire [7:0] uo, drive, oe;
    tt_um_unlighter_weave2 dut(.ui_in(ui),.uo_out(uo),.uio_in(pins),
        .uio_out(drive),.uio_oe(oe),.ena(1'b1),.clk(clk),.rst_n(rst_n));
    reg [31:0] packet;
    integer i, f, s, k, r;
    reg [15:0] stimulus;
    realtime half_period;
    task tick;
        begin #(half_period); clk=1; #(half_period); clk=0; end
    endtask
    initial begin
        if (!$value$plusargs("half=%f",half_period)) half_period = 5.0;
        f=$fopen("stim.txt","r");
        r=$fscanf(f,"%h",pins);
        repeat(16) tick;
        rst_n=1;
        repeat(16) tick;
        s=$fopen("image.txt","r");
        while ($fscanf(s,"%h",packet)==1) begin
            for (i=31;i>=0;i=i-1) begin
                ui={7'b0,packet[i]};
                repeat(5) tick;
                ui[1]=1;
                repeat(5) tick;
            end
            ui=0;
            repeat(5) tick;
            ui=4;
            for (k=0;k<6 && !uo[5];k=k+1) tick;
        end
        if (!uo[5]) $fatal(1,"No launch");
        $display("%02h%02h%02h",uo,drive,oe);
        while ($fscanf(f,"%h",stimulus)==1) begin
            {ui,pins}=stimulus;
            tick;
            $display("%02h%02h%02h",uo,drive,oe);
        end
        $finish;
    end
endmodule
