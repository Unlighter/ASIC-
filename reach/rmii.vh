wire invariant = (!queued || (!pending && gap!=0 && !sending)) &&
                     (!pending || (gap!=0 && !sending)) &&
                     (gap<=48) && (!previous || (!pending && !queued)) && (!sending || gap==0);
    always @(posedge clk) begin
        if ($initstate) assume(reset || invariant);
        else begin
            assert(invariant);
            if ($past(reset)) assert(!queued && !pending && !sending);
            else begin
                if (pending && !$past(pending)) begin
                    assert($past(previous && !valid && !invalid && type_ok && phase==0));
                    assert($past(crc)==32'hdebb20e3 && $past(count)>=72 && $past(count)<=1526);
                    assert($past(position)<$past(count)-13);
                    assert((($past(observed) ^ $past(filter)) & $past(mask))==0);
                    assert(gap==48 && saved==$past(observed));
                end
                if (queued && !$past(queued)) assert($past(pending && approve));
                if (sending && !$past(sending)) begin
                    assert($past(gap)==1 && $past(!valid && !previous));
                    assert($past(queued || (pending && approve)));
                    assert(sub==0 && number==0 && outgoing==32'hffffffff);
                end
                if ($past(valid)) assert(!pending && !queued);
                if ($past(gap>1 && !previous && !valid)) assert(gap==$past(gap)-1);
                if ($past(!previous && !valid && gap==1)) assert(!pending && !queued);
                if ($past(valid && count>=8))
                    assert(crc==$past(next_rx));
            end
        end
    end
