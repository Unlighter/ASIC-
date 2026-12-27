// Drive the same public pins on RTL and the extracted gate netlist.
`timescale 1ns/1ps
module field_tb;
    reg clk = 0, reset_n = 0;
    reg [7:0] ui = 4;
    wire [7:0] uo, dio, oe;
    integer rx, tx, sample, count;

    tt_um_unlighter_rivet dut(.clk(clk), .rst_n(reset_n), .ena(1'b1),
        .ui_in(ui), .uo_out(uo), .uio_in(8'hff), .uio_out(dio), .uio_oe(oe));
    initial begin
        rx = $fopen("stimulus.raw","rb");
        tx = $fopen("pins.raw","wb");
        if (!rx || !tx) $fatal(1,"cannot open vectors");
        count = 0;
        sample = $fgetc(rx);
        while (sample >= 0) begin
            ui = sample[7:0];
            reset_n = count >= 12;
            #12.5 clk = 1;
            #12.5 clk = 0;
            if (count > 24 && ((^uo[7:1]) === 1'bx || uo[7:5] != 0 || oe !== 0))
                $fatal(1,"unexpected flags or driver at %0d %h %h",count,uo,oe);
            $fwrite(tx,"%c",{4'd0,uo[4:1]});
            count = count + 1;
            sample = $fgetc(rx);
        end
        $fclose(rx);
        $fclose(tx);
        $display("Checked %0d clocks",count);
        $finish;
    end
endmodule
