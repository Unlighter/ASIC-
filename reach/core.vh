// Assume the invariant on an arbitrary predecessor or start at reset.
    wire invariant = count <= 1024 && !(count == 1024 && half) &&
                     (!active || (!half && count != 0)) &&
                     (!execute || (active && !halted && !fault && delay==0 && legal));
    always @(posedge clk) begin
        if ($initstate) assume(reset || invariant);
        else begin
            assert(invariant);
            if ($past(reset)) begin
                assert(!active && count == 0 && !half && !fault && !halted);
            end else begin
                if ($past(write)) begin
                    assert(!$past(active) && $past(half) && $past(count) < 1024);
                    assert(!half && count == $past(count)+1);
                end
                if ($past(active)) assert(count == $past(count));
                if ($past(!active) && active) begin
                    assert($past(command && !legacy && cmd == 3 && !half));
                    assert(pc == $past(data[9:0]) && legal);
                end
                if ($past(active && !legal && !halted && !fault) && active)
                    assert(fault && !execute && pads == 0);
                if ($past(commit && !blocked && ext == 0 && take) && active)
                    assert(pc == $past(ins[25:16]));
                if ($past(commit && blocked) && active)
                    assert(execute && pc == $past(pc));
            end
            if (transfer || approve) assert(active && legal && execute && !host && !reset);
            if (approve) assert(pending && payload != 0);
            if (write) assert(!active && !reset && half && count < 1024);
        end
    end
