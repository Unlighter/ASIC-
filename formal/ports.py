"""Add properties in build/ only. The submitted Verilog stays byte-identical."""
from pathlib import Path

checks = {
    "usb": """
        assert(!drive || pair != 3);
        assert(!configured || address != 0);
        assert(!frozen || configured);
        if ($past(clear)) begin
            assert(!drive && !configured && address == 0 && !frozen);
        end else begin
            if (address != $past(address))
                assert($past(valid && finish && pid == 8'hd2 &&
                             expect_pid == IN0 && stage == WRITE_STATUS && action == 1));
            if ($past(frozen && !(finish && valid && pid == 8'hd2)))
                assert(frozen && held_report == $past(held_report));
        end
""",
    "ethernet": """
        assert(!tx_line || tx_en);
        assert(!sending || !queued);
        if ($past(reset)) assert(!tx_en && !sending && !queued);
        else begin
            if (sending && !$past(sending))
                assert($past(queued && gap == 0 && !carrier));
            if (hits != $past(hits))
                assert($past(!carrier && previous && !malformed &&
                    count >= 72 && count <= 1526 && match_type && crc == 32'hdebb20e3));
            if ($past(sending && sub == 2)) assert(tx_en && tx_line != $past(tx_line));
        end
"""
}
for name, body in checks.items():
    source = Path(f"src/{name}.v").read_text()
    prefix, end = source.rsplit("endmodule", 1)
    assert not end.strip()
    Path(f"build/{name}_check.v").write_text(prefix + """
    reg past_valid = 0;
    always @(posedge clk) begin
        if (!past_valid) assume(reset);
        past_valid <= 1;
        if (past_valid) begin
""" + body + """
        end
    end
endmodule
""")
