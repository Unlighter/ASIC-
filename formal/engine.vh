/*
 * Copyright (c) 2026 Aditya Bhoj
 * SPDX-License-Identifier: Apache-2.0
 *
 * Signum - Instruction retirement and fault assertions.
 */

wire executing = active && !reset && !stop && !pause;
    wire aborted = executing && (!legal || op == 31 || op == 24 ||
        (op == 27 && pin != ins[20]) || (blocked && age >= ins[11:0]));
    wire fired = send_byte || receive_byte || stage || release_peer;
    always @(posedge clk) begin
        if (!$initstate) begin
            if ($past(reset || stop)) assert(!active && !handling && !pads && !marker);
            if ($past(aborted)) begin
                assert(!pads && !marker && epc == $past(pc) && !$past(fired));
                assert(errors == ($past(errors)==255 ? 255 : $past(errors)+1));
                assert(crc == $past(crc) && shift == $past(shift) && patch == $past(patch));
                if ($past(handling || vector==255 || {1'b0,vector}>=length))
                    assert(!active && !handling);
                else
                    assert(active && handling && pc==$past(vector) && !pause && !age);
            end
            if ($past(executing && legal && blocked && age < ins[11:0])) begin
                assert(!$past(fired) && active && pc==$past(pc) && age==$past(age)+1);
                assert(pads==$past(pads) && handling==$past(handling));
            end
            if ($past(executing && legal && !blocked && op==12))
                assert($past(receive_byte) && active && !age);
            if ($past(executing && legal && op==25)) assert(active && !handling && pc==$past(ins[15:8]));
            if ($past(executing && legal && op==15)) assert(pause==$past(ins[11:0]));
            if ($past(active && !reset && !stop && pause!=0))
                assert(pc==$past(pc) && pause==$past(pause)-1 && !$past(fired));
            if ($past(fired)) begin
                assert($past(executing && legal && !blocked));
                assert($past({release_peer,stage,receive_byte,send_byte}) ==
                       $past({op==29,op==28,op==12,op==13}));
            end
        end
    end
