# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - I2C target and register-read integration tests.

"""Pin-only open-drain target. Drive and sample at wire events, not CPU PCs."""
import os
from pathlib import Path

import cocotb
from cocotb.triggers import FallingEdge
from peers import query, upload, write
from read_register import source
from test import start


async def target(dut, data, nack=0, fault=None):
    # First two bytes are writes. Byte 3 follows the repeated START.
    expected = [0xa4, 0x37, 0xa5, *data]
    end = nack or len(expected)
    scl = sda = 1
    started = False
    restarts = byte = bit = word = 0
    stretch = rise = fall = 0
    for t in range(18000):
        await FallingEdge(dut.clk)
        drive = int(dut.uio_oe.value)
        assert drive & ~3 == 0
        assert drive & int(dut.uio_out.value) == 0, "active high on an open-drain bus"
        clk, level = int((drive & 2) == 0), int((drive & 1) == 0)

        # Pull low during the low phase before the sample. Release the
        # previous target bit on the falling edge, never with SCL high.
        if started and not scl and byte < end:
            if bit == 8 and byte < 3:
                level &= int(nack == byte+1)
            elif byte >= 3 and bit < 8:
                level &= (expected[byte] >> (7-bit)) & 1
            if fault == "collision" and (byte,bit) == (0,0):
                level = 0
            if fault == "stuck" and (byte,bit) == (0,1):
                clk = 0
            elif (byte,bit) == (0,2) and clk and stretch < 137:
                clk = 0
                stretch += 1
        elif started and scl and clk:
            # Hold the target's externally driven value until SCL falls.
            if (bit == 8 and byte < 3) or (3 <= byte < end and bit < 8):
                level &= sda
            if fault == "collision" and (byte,bit) == (0,0):
                level = 0

        if scl and clk and sda != level:
            if sda:
                if started:
                    assert (byte,bit) == (2,0)
                    restarts += 1
                started = True
            else:
                assert started and byte == end
                assert restarts == int(byte >= 3)
                assert stretch == 137
                dut.uio_in.value = 255
                return
        if started and scl and not clk:
            if rise:
                assert t-rise >= 60, "short SCL high phase"
                if bit < 8:
                    word = word*2 + sda
                    bit += 1
                else:
                    assert word == expected[byte]
                    assert sda == int(byte+1 in (nack,len(expected)))
                    byte += 1
                    bit = word = 0
            fall = t
            rise = 0
        if started and not scl and clk:
            assert t-fall >= 65, "short SCL low phase"
            # The rise before a repeated START or STOP is not a payload bit.
            if byte < end and (byte != 2 or restarts):
                if (bit == 8 and byte < 3) or (byte >= 3 and bit < 8):
                    assert drive == 0, "controller did not release SDA to target"
                rise = t
        scl, sda = clk, level
        dut.uio_in.value = 252 | (clk << 1) | level
        if fault and started and t > 5200:
            assert drive == 0
            dut.uio_in.value = 255
            return
    raise AssertionError("no STOP")


@cocotb.test()
async def register_read(dut):
    await start(dut, int(os.getenv("SIGNUM_PERIOD_PS","20000")))
    await upload(dut, 0, source(0x52, 0x37, 4, True))
    await upload(dut, 1, (Path(__file__).parent/"examples"/"collect.w").read_text())
    await write(dut, 0x40, 2)
    for nack, fault, cause in [(1,None,65), (2,None,65), (3,None,65),
                               (0,"collision",3), (0,"stuck",142), (0,None,0)]:
        data = [0x80,0x00,0xff,0x4b]
        device = cocotb.start_soon(target(dut, data, nack, fault))
        await write(dut, 0x40, 1)
        await device
        assert await query(dut, 7) >> 8 == cause
        assert await query(dut, 6, 6) & 255 == (0 if cause else 4)
        assert await query(dut, 0x16, 6) == (0 if cause else 4)
        assert await query(dut, 6, 7) & 255 == nack
        assert int(dut.uio_oe.value) == 0
        assert await query(dut, 0x43) == (0x12 if cause else 0x30)
        if cause:
            assert await query(dut, 0x16, 0) == 0
        else:
            for i, value in enumerate(data):
                assert await query(dut, 6, i) == value
                assert await query(dut, 0x16, i) == value
