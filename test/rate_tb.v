// One isolated USB receiver. Each trial starts with a clean reset and J.
`timescale 1ns/1ps
module rate_tb;
    reg clk = 0, reset;
    reg [1:0] bus;
    wire complete, valid;
    wire [7:0] pid;
    wire [63:0] payload;
    wire [3:0] length;
    integer stim, events, symbol, trial;
    rivet_usb_rx rx(.clk(clk),.reset(reset),.muted(1'b0),.bus(bus),
`ifdef FAST
        .full(1'b1),
`endif
        .finish(complete),.valid(valid),.pid(pid),.payload(payload),.length(length));
    initial begin
        stim = $fopen("bus.raw","rb");
        events = $fopen("packets.txt","w");
        if (!stim || !events) $fatal;
        trial = -1;
        symbol = $fgetc(stim);
        while (symbol>=0) begin
            if (symbol[3]) trial = trial+1;
            reset = symbol[2];
            bus = symbol[1:0];
            #1 clk = 1;
            #1 clk = 0;
            if (valid)
                $fdisplay(events,"%0d %h %h %h",trial,pid,length,payload);
            symbol = $fgetc(stim);
        end
        $fclose(stim);
        $fclose(events);
        $finish;
    end
endmodule
