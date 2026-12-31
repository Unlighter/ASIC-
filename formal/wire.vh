/*
 * Copyright (c) 2026 Aditya Bhoj
 * SPDX-License-Identifier: Apache-2.0
 *
 * Signum - Parallel CRC and symbol receiver assertions.
 */

// No assumptions on the table, command, pin levels or CRC state.
    wire [31:0] one = (crc >> 1) ^ (crc[0]!=symbol[0] ? 32'hedb88320 : 0);
    wire [31:0] two = (one >> 1) ^ (one[0]!=symbol[1] ? 32'hedb88320 : 0);
    wire configuring = configure && command==8'h50;
    (* anyconst *) reg [5:0] row;
    always @(posedge clk) begin
        if (!$initstate) begin
            assert(!(failed && passed));
            if ($past(reset)) begin
                assert(!enabled && !busy && !events && !hits && !misses && rows[row]==0);
            end else begin
                if ($past(enabled)) begin
                    assert(rows[row]==$past(rows[row]));
                    assert(limit==$past(limit) && injury==$past(injury));
                    assert(pattern==$past(pattern) && offset==$past(offset));
                end
                if ($past(accept && !enabled && command=={2'b10,row} && !value[15:6]))
                    assert(rows[row]==$past(value[5:0]));
                if ($past(configuring)) assert(!events && !busy && !misses && !hits);
                else if ($past(stream)) begin
                    assert(busy && !failed && !passed);
                    assert(count==($past(count)==16383 ? 16383 : $past(count)+1));
                    assert(crc==($past(preamble) ? $past(crc) : $past(two)));
                    assert((errors & $past(errors))==$past(errors));
                    assert(state==($past(mode[4]) ? $past(step[3:0]) : 0));
                    assert(emitted==$past(mode[4] && step[4]));
                    if ($past(mode[4] && step[5])) assert(errors[4]);
                    if ($past(count==16383)) assert(errors[5]);
                    assert(injected==$past(mode[5] && count==injury[13:0] &&
                                          !errors[5] && |injury[15:14]));
                end else if ($past(busy)) begin
                    assert(!busy && (passed || failed));
                    assert(reason==$past(verdict) && passed==(reason==0));
                    assert(last_crc==$past(crc) && last_count==$past(count));
                    if (passed) begin
                        assert(!$past(errors));
                        if ($past(mode[2])) assert(last_crc==32'hdebb20e3);
                        if ($past(limit)) assert(last_count==$past(limit));
                        if ($past(mode[3])) assert(last_count>$past(offset) && !$past(remaining));
                        assert(hits==($past(hits)==255 ? 255 : $past(hits)+1));
                    end else assert(misses==($past(misses)==255 ? 255 : $past(misses)+1));
                end else assert(!events && !busy);
            end
        end
    end
