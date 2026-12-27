// Independent read-only serial flash peer and host transcript monitor.
`timescale 1ns/1ps
module boot_tb;
    reg clk=0,reset=1;
    always #12.5 clk=!clk;
    wire cs,sck,mosi,ss,sclk,data,done,fault,backup;
    reg [7:0] rom [0:65535];
    reg [31:0] command=0,host=0;
    integer edges=0, words=0, bits=0, file, wanted, start_at;
    wire [15:0] address = command[15:0]+((edges-32)>>3);
    wire miso = edges<32 ? 1'b0 : rom[address][7-(edges%8)];
    always @(posedge cs) begin edges=0;command=0;end
    always @(posedge sck) if (!cs) begin
        if (edges<32) command={command[30:0],mosi};
        edges=edges+1;
        if (edges==32 && command!==(backup ? 32'h03008000 : 32'h03000000)) $fatal(1,"read opcode");
    end
`ifdef WEAVE
    localparam TARGET=2;
`else
    localparam TARGET=1;
`endif
    rivet_boot #(.TARGET(TARGET)) loader(clk,reset,miso,cs,sck,mosi,ss,sclk,data,done,fault,backup);
    always @(posedge sclk) begin
        if (!cs || ss || wanted==2) $fatal(1,"unverified host clock");
        host={host[30:0],data};
        bits=bits+1;
    end
    always @(posedge ss) if (bits!=0) begin
        if (bits!=32 || backup!=(wanted==1)) $fatal(1,"wrong slot or frame");
        if (host!=={rom[start_at],rom[start_at+1],rom[start_at+2],rom[start_at+3]})
            $fatal(1,"frame %d mismatch",words);
        start_at=start_at+4;
        bits=0;
        words=words+1;
    end
    wire [7:0] uo,drive,oe;
    reg [7:0] pins=255;
    tt_um_unlighter_rivet dut({5'd0,ss,sclk,data},uo,pins,drive,oe,1'b1,clk,!reset);
`ifndef WEAVE
    task uart(input [7:0] x);
        integer i;
        reg [9:0] record;
        begin
            record={1'b1,x,1'b0};
            for (i=0;i<10;i=i+1) begin
                @(negedge clk);pins[0]=record[i];
                repeat (347) @(posedge clk);
            end
        end
    endtask
    reg [7:0] reply=0;
    integer strobes=0;
    always @(posedge drive[5]) if (done && !drive[7]) begin
        reply={reply[6:0],drive[4]};
        strobes=strobes+1;
    end
`endif
    initial begin
        if (!$value$plusargs("want=%d",wanted)) $fatal;
        start_at=(wanted==1 ? 32768 : 0)+8;
        file=$fopen("rom.bin","rb");
        if ($fread(rom,file)!=65536) $fatal;
        $fclose(file);
        repeat(12) @(negedge clk);
        reset=0;
        wait(done || fault);
        repeat(12) @(negedge clk);
        if (wanted==2) begin
            if (!fault || done || !ss || !cs || words || oe) $fatal(1,"fail-closed");
        end else begin
            if (!done || fault || words!={rom[wanted*32768+6],rom[wanted*32768+7]}) $fatal(1,"completion");
`ifdef WEAVE
            if (oe!==1 || drive!==1 || !uo[1]) $fatal(1,"engine did not start");
`else
            uart(8'ha5);uart(8'h5a);uart(8'ha5);
            repeat(600) @(negedge clk);
            if (reply!==8'h11 || strobes!=8) $fatal(1,"missing release response");
`endif
        end
        $display("target %d result %d frames %d",TARGET,wanted,words);
        $finish;
    end
    initial begin repeat(2400000) @(negedge clk); $fatal(1,"timeout"); end
endmodule
