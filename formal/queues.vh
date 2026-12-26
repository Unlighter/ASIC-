// Pick any successful enqueue. Track its position across simultaneous
// push/pop, stalls, bank swaps and wraparound until dequeue or abort.
// Marks are unconstrained, so this applies to every accepted element.
(* anyseq *) wire mark_tx, mark_rx;
reg track_tx, track_rx;
reg [7:0] tx_value;
reg [15:0] rx_value;
reg [2:0] tx_ahead, rx_ahead;
reg [1:0] tx_slot, rx_slot;
reg initialized = 0;
always @(posedge clk) begin
    initialized <= 1;
    if (!initialized) assume(reset);
    if (reset || abort_cmd) begin
        track_tx <= 0;
        track_rx <= 0;
    end else begin
        if (inbound && mark_tx && !track_tx) begin
            tx_slot <= tw;
            tx_ahead <= nt-consume;
            track_tx <= 1;
            tx_value <= data[7:0];
        end else if (consume && track_tx) begin
            if (tx_ahead == 0) track_tx <= 0;
            else tx_ahead <= tx_ahead-1;
        end
        if (publish && mark_rx && !track_rx) begin
            rx_slot <= rw;
            rx_ahead <= nr-outbound;
            track_rx <= 1;
            rx_value <= {1'b0,epoch[6:0],y};
        end else if (outbound && track_rx) begin
            if (rx_ahead == 0) track_rx <= 0;
            else rx_ahead <= rx_ahead-1;
        end
    end
    if (initialized) begin
        assert(nt<=4 && nr<=4);
        assert(tw==tr+nt[1:0]);
        assert(rw==rr+nr[1:0]);
        if (ready) assert(!rx[rr][15]);
        if (track_tx) begin
            assert(tx_ahead < nt && tx_slot == tr+tx_ahead[1:0]);
            assert(tx[tx_slot] == tx_value);
            if (tx_ahead==0 && consume) assert(tx[tr]==tx_value);
        end
        if (track_rx) begin
            assert(rx_ahead < nr && rx_slot == rr+rx_ahead[1:0]);
            assert(rx[rx_slot] == rx_value);
            if (rx_ahead==0 && outbound) assert(reply==rx_value);
        end
        if (request && command==5) assert(inbound == !reply[15]);
        if (request && command==6) assert(outbound == !reply[15]);
        if ($past(consume && track_tx && tx_ahead==0 && !reset && !abort_cmd))
            assert(x==$past(tx_value));
    end
end
