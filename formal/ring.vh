/*
 * Copyright (c) 2026 Aditya Bhoj
 * SPDX-License-Identifier: Apache-2.0
 *
 * Signum - Mailbox and station interconnect assertions.
 */

// Check actual top-level wiring, including wrap-around and simultaneous
    // host activity. A valid consumer never reads an empty slot.
    genvar k;
    generate for (k=0;k<4;k=k+1) begin: link_check
        localparam SRC = (k+3)%4;
        always @(posedge clk) begin
            if (!$initstate) begin
                assert(!($past(push[SRC]) && $past(full[k])));
                assert(!($past(pop[k]) && !$past(full[k])));
                if ($past(restart || (accept && flush))) assert(!full[k]);
                else if ($past(full[k])) begin
                    assert(full[k] == !$past(pop[k]));
                    assert(mail[k] == $past(mail[k]));
                end else begin
                    assert(full[k] == $past(push[SRC]));
                    if ($past(push[SRC])) assert(mail[k] == $past(outgoing[SRC]));
                end
                if ($past(accept)) assert(!$past(stage[SRC] || release_peer[SRC]));
                if ($past(accept && launch && mask[k] && !restart))
                    assert(active[k] && $past(ready[k]));
                if ($past(accept && stop && mask[k])) assert(!active[k]);
                if ($past(accept && command==8'h40 && (!group || (ready & mask)!=mask)))
                    assert(!($past(launch)));
            end
        end
    end endgenerate
    always @(posedge clk) begin
        if (!rst_n || restart || owns) assert(uio_oe==0);
        if (enabled) assert(uio_oe[7:6]==0);
        if (owns && (boot_op==8'h40 || (boot_op[7:6]==0 && boot_op[3:0]>=1 && boot_op[3:0]<=4)))
            assert(boot_rejected==(answer!={8'h5a,boot_op}));
        if (owns) assert(accept==commit && command==boot_op && data==boot_value);
        if (!$initstate && !$past(reset || owns)) begin
            if ($past(finish && (bits!=32 || crc!=0))) begin
                assert(response==16'he0ff && bad_frame && !$past(accept));
            end
            if ($past(!cs && !last_clk && sck && bits==63)) assert(bits==63);
            if ($past(!cs && !last_clk && sck))
                assert(crc == ({ $past(crc[6:0]),1'b0 } ^
                       (($past(crc[7]) != $past(mosi)) ? 8'h07 : 8'h00)));
        end
    end
