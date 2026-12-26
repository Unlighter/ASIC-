// Capture the stimulus sampled on the rising edge and the corresponding
// registered result. Only top-level pins enter the exported traces.
integer log_file;
reg [15:0] levels;
initial log_file = $fopen("../build/pins.txt","w");
always @(posedge clk) begin
    levels = {ui_in,uio_in};
    if (!rst_n) $fdisplay(log_file,"reset");
    else begin
        #1;
        $fdisplay(log_file,"%h",{levels,uo_out,uio_out,uio_oe});
    end
end
