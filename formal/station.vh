/*
 * Copyright (c) 2026 Aditya Bhoj
 * SPDX-License-Identifier: Apache-2.0
 *
 * Signum - Program memory ownership and launch assertions.
 */

// The parent issues group commands only when the mask is valid.
// No assumptions on instruction memory, neighbor data or SPI payload.
    wire invariant =
        (!pending || (!active && !pending_start && length!=0 && !half)) &&
        (!pending_start || (!active && !pending && grant!=0 && length==grant && loaded)) &&
        length <= 256 && (!half || length < 256) &&
        (!active || (length != 0 && !half && grant == 0)) &&
        (grant == 0 || (!half && length <= grant && grant <= 256 &&
                        {1'b0,entry} < grant));
    always @(posedge clk) begin
        assume(!group_start || (ready && accept && !selected && !stop));
        assume(!stop || (accept && !selected));
        if ($initstate) assume(reset || invariant);
        else begin
            assert(invariant);
            if ($past(reset)) begin
                assert(!active && !half && !grant && !length && !handling);
            end else begin
                assert(pending == $past(write));
                assert(pending_start == $past(peer_launch && can_launch));
                if ($past(pending)) assert(!$past(active || start));
                if ($past(write)) begin
                    assert(pending_word==$past(word) && pending_address==$past(length[7:0]));
                    assert(!$past(active) && $past(length) < 256);
                    assert(!$past(start) && !half && length == $past(length)+1);
                    if ($past(remote)) begin
                        assert($past(grant > length && peer_write && !accept));
                        assert($past(word) == $past(peer_data));
                    end else begin
                        assert($past(half && accept && selected && cmd==3 && grant==0));
                        assert($past(word) == {$past(value),$past(low)});
                    end
                end
                if ($past(active)) begin
                    assert(length == $past(length) && vector == $past(vector));
                    assert(entry == $past(entry) && !$past(write));
                end
                if ($past(!active) && active) begin
                    assert($past(group_start || (pending_start && grant!=0 && grant==length)));
                    assert(!grant && !half && pc == $past(entry) && {1'b0,pc}<length);
                    assert($past(address)==pc && !handling && !pads && !errors);
                end
                if ($past(stop)) begin
                    assert(!active && !handling && !grant && !pads);
                    if ($past(grant!=0)) assert(length==0);
                end
                if ($past(grant!=0 && !stop && !(host && cmd==1) && !start))
                    assert(grant == $past(grant));
                if ($past(!active && !write && !start && !stop && !accept))
                    assert(!active && length == $past(length));
                if ($past(grant!=0 && length<grant)) assert(!active);
            end
        end
    end
