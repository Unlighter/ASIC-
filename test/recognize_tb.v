// Replay host and UART inputs. Record the effective SPI drive every clock.
`timescale 1ns/1ps
module recognize_tb;
    reg clk = 0, reset_n = 0;
    reg [7:0] ui = 4, pins = 255;
    wire [7:0] uo, dio, oe;
    integer rx, tx, sample, count;
    tt_um_unlighter_rivet dut(.clk(clk), .rst_n(reset_n), .ena(1'b1),
        .ui_in(ui), .uo_out(uo), .uio_in(pins), .uio_out(dio), .uio_oe(oe));
    initial begin
        rx = $fopen("stimulus.raw","rb");
        tx = $fopen("pins.raw","wb");
        if (!rx || !tx) $fatal(1,"cannot open vectors");
        count = 0;
        sample = $fgetc(rx);
        while (sample >= 0) begin
            ui = sample[7:0];
            pins = $fgetc(rx);
            reset_n = count >= 12;
            #12.5 clk = 1;
            #12.5 clk = 0;
            if (count > 24 && ((^oe) === 1'bx || (^(dio & oe)) === 1'bx || oe[3:0] != 0))
                $fatal(1,"unexpected driver at %0d %h %h",count,dio,oe);
            $fwrite(tx,"%c",{oe[7:4],(dio[7:4] & oe[7:4])});
            count = count + 1;
            sample = $fgetc(rx);
        end
        $fclose(rx);
        $fclose(tx);
        $finish;
    end
endmodule
