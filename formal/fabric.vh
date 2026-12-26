// Induction is over the real top and run store. Base and step are
// checked together without constraining a legal path into any mode.
wire consistent = legal_mode && live_size <= 64 && (!recording || live_size<64) &&
    (!starting || live_size==0) &&
    (!leased || (quiescent && !writing)) &&
    (!relay || live_size==64) &&
    (!eth || (live_size>=30 && size=={live_size,1'b0}));
reg past_ok, old_lease, old_stop, bad;
reg [6:0] old_size;
reg [1:0] old_mode;
always @(posedge clk) begin
    past_ok <= reset || consistent;
    old_lease <= consistent && leased && !reset;
    old_stop <= issue && cmd==0 && value==0;
    old_size <= live_size;
    old_mode <= mode;
    bad <= !reset && finish && (bits!=32 || crc!=0);
end

always @* begin
    assert(!past_ok || consistent);
    if (old_lease) begin
        assert(live_size == old_size);
        assert(mode == (old_stop ? 0 : old_mode));
    end
    if (bad) assert(bad_frame && response==16'he0ff);
    if (accept) begin
        assert(!transfer);
        assert(lane_cmd == packet[30:24] && lane_data == packet[23:8]);
    end
    if (transfer) begin
        assert(relay && !reset && !accept);
        assert(lane_cmd==(send_byte ? 5 : 6));
        assert(lane_data=={8'b0,payload});
    end
    if (!ena || !rst_n || reset) assert(!uio_oe && uo_out[4:1]==0);
    if (consistent && leased && issue && cmd==0 && value!=0)
        assert(answer==16'he030);
    if (consistent && relay && !reset)
        assert(port==relay_pads);
end
