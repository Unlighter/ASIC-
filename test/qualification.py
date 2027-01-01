# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Pin-level regression for the four stations.

"""External-pin regression on the same SPI port as the board and gate job."""
import json
import os
from pathlib import Path

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge

from formats import FORMATS
from links import program
import modbus
from observe import observe
from peers import query, upload, write
from rig import fingerprint
from slots import slot
from test import encode, start
from trial import check_pads

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence"
PERIOD = int(os.environ["SIGNUM_PERIOD_PS"])


def pins(dut):
    # Use int() on each bus so that X and Z in a digital result fail the test.
    return (int(dut.uo_out.value) << 16 | int(dut.uio_out.value) << 8 |
            int(dut.uio_oe.value))


async def launch(dut, mask):
    # A normal command reader would miss the first few clocks after CS rises.
    word = encode(0x40, mask)
    await FallingEdge(dut.clk)
    for i in reversed(range(32)):
        bit = word >> i & 1
        for phase in (0, 2):
            dut.ui_in.value = bit | phase
            await ClockCycles(dut.clk, 5)
            await FallingEdge(dut.clk)
    dut.ui_in.value = 0
    await ClockCycles(dut.clk, 5)
    await FallingEdge(dut.clk)
    dut.ui_in.value = 4
    for _ in range(6):
        await FallingEdge(dut.clk)
        if pins(dut) & 0x200000:
            return
    raise AssertionError("programs did not start")


async def capture(dut, hz, sources, stimulus):
    # Each interface keeps its specified clock, rounded to the nearest 2 ps.
    await start(dut, 2 * round(5e11 / hz))
    for n, source in enumerate(sources):
        await upload(dut, n, source)
    await launch(dut, (1 << len(sources)) - 1)
    samples = [pins(dut)]
    for inputs in stimulus:
        dut.uio_in.value = inputs
        await FallingEdge(dut.clk)
        samples.append(pins(dut))
    return samples


@cocotb.test()
@cocotb.parametrize(encoder=list(FORMATS.values()))
async def transmitter(dut, encoder):
    protocol = encoder.__name__
    reference = json.loads((EVIDENCE / "trial.json").read_text())[protocol]
    data = bytes.fromhex(reference["payload"])
    case = encoder(*data)
    assert case.hz == reference["hz"]
    code = case.sources()
    trace = await capture(dut, case.hz, code + ["halt"] * (4-len(code)),
                          bytes([255]) * (len(case.levels)+2))
    check_pads(case, trace)
    fields = observe(protocol, data, trace[1:-2])
    assert fields == reference["fields"]
    assert fingerprint(trace) == reference["sha256"]


@cocotb.test()
async def modbus_register(dut):
    # A single FC03 request without the error prefix in the recorded exchange.
    idle = bytes([255]) * 1600
    request = bytes.fromhex("010312340001c0bc")
    inputs = idle + modbus.wire(request) + idle * 4
    trace = await capture(dut, modbus.HZ, modbus.stations(), inputs)
    first, response = modbus.read_line(trace)
    assert first - 1 - len(inputs) + 6400 >= 1540
    assert response == bytes.fromhex("010302b76e4e58")


@cocotb.test()
async def modbus_bad_crc_then_retry(dut):
    row = json.loads((EVIDENCE / "modbus.json").read_text())[1]
    inputs = modbus.stimulus(bytes.fromhex(row["request"]))
    trace = await capture(dut, modbus.HZ, modbus.stations(), inputs)
    first, response = modbus.read_line(trace)
    assert first - 1 - len(inputs) + 6400 == row["silence"]
    assert response.hex() == row["reply"]
    assert fingerprint(trace) == row["sha256"]


async def reset_to_host(dut):
    dut.rst_n.value = 0
    dut.ui_in.value = 4
    await FallingEdge(dut.clk)
    assert int(dut.uio_oe.value) == 0
    await ClockCycles(dut.clk, 12)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 12)
    assert not int(dut.uio_oe.value)
    assert await query(dut, 0x43) == 0


@cocotb.test()
async def reset_while_driving(dut):
    await start(dut, PERIOD)
    await upload(dut, 0, "drive 11\nloop: jump loop")
    await write(dut, 0x40, 1)
    assert pins(dut) & 0xffff == 0x303
    await reset_to_host(dut)
    assert await query(dut, 0x40, 1) == 0xe040
    await upload(dut, 0, "drive z0\nloop: jump loop")
    await write(dut, 0x40, 1)
    assert pins(dut) & 0xffff == 1


@cocotb.test()
async def interrupted_flash(dut):
    await start(dut, PERIOD)
    dut.rst_n.value = 0
    dut.ui_in.value = 5
    await ClockCycles(dut.clk, 12)
    dut.rst_n.value = 1
    image = slot(2, program("11"))
    edges = address = previous = 0
    # Return a valid header and program. Interrupt the checksum before launch.
    for _ in range(1024 + 64*len(image)):
        await FallingEdge(dut.clk)
        assert not int(dut.uio_oe.value)
        out = int(dut.uo_out.value)
        if out & 128:
            assert edges == 0
            continue
        clock = out >> 1 & 1
        if clock and not previous:
            if edges < 32:
                address = address * 2 + (out >> 2 & 1)
            edges += 1
        if previous and not clock and edges >= 32:
            i = edges - 32
            if i == len(image)*8 - 12:
                break
            dut.ui_in.value = 5 | ((image[i//8] >> (7-i%8) & 1) << 3)
        previous = clock
    else:
        raise AssertionError("flash read stopped before the checksum")
    assert address == 0x03000000
    await reset_to_host(dut)
    assert await query(dut, 5) == 0
    assert await query(dut, 0x44) == 0


@cocotb.test()
async def retry_after_backpressure(dut):
    await start(dut, PERIOD)
    await upload(dut, 0, """.trap retry
        li r0 42
        send r0 8
        li r0 85
        send r0 4
        halt
        retry: wait 6 1 256
        recover again
        again: send r0 8
        halt""")
    await upload(dut, 1, "delay 64\nrecv r0 8\nrecv r1 64\nhalt")
    await write(dut, 0x40, 3)
    assert await query(dut, 7) == 0x8d03
    assert await query(dut, 10) == 0x100
    assert await query(dut, 0x16, 0) == 42
    assert await query(dut, 0x16, 1) == 85
    assert await query(dut, 0x43) == 0x30


@cocotb.test()
async def four_uart_channels(dut):
    await start(dut, PERIOD)
    values = (0x35, 0xc1, 0x00, 0xff)
    streams = [[0] + [v >> i & 1 for i in range(8)] + [1] for v in values]
    # Use the nearest whole number of clocks per 1 Mbaud bit.
    clocks = round(1_000_000 / PERIOD)
    for n, bits in enumerate(streams):
        source = "".join(f"drive z{b}\ndelay {clocks-1}\n" for b in bits)
        await upload(dut, n, source + "halt")
    await launch(dut, 15)
    for bits in zip(*streams):
        expected = sum(b << (2*i) for i, b in enumerate(bits))
        for _ in range(clocks):
            await FallingEdge(dut.clk)
            assert pins(dut) == 0x200055 | (expected << 8)
    await FallingEdge(dut.clk)
    assert pins(dut) == 0


@cocotb.test()
async def half_word_blocks_group(dut):
    await start(dut, PERIOD)
    await upload(dut, 0, "drive 10\nloop: jump loop")
    await upload(dut, 1, "halt")
    await write(dut, 0x12, 0)
    assert await query(dut, 0x40, 3) == 0xe040
    assert await query(dut, 0x43) == 0x10
    assert not int(dut.uio_oe.value)
    await write(dut, 0x13, 0)
    await write(dut, 0x40, 3)
    assert pins(dut) & 0xffff == 0x203


@cocotb.test()
async def receiver_pin_ownership(dut):
    await start(dut, PERIOD)
    for n in (0, 3):
        await upload(dut, n, "drive 11\nloop: jump loop")
    await write(dut, 0x40, 9)
    assert int(dut.uio_oe.value) == 0xc3
    await write(dut, 0x50, 1)
    assert int(dut.uio_oe.value) == 3
    assert await query(dut, 0x43) & 15 == 9
    await write(dut, 0x50, 0)
    assert int(dut.uio_oe.value) == 0xc3


@cocotb.test()
async def grant_revocation(dut):
    await start(dut, PERIOD)
    await upload(dut, 2, "drive 11\nhalt", peer=True)
    assert await query(dut, 0x22, 0) == 0xe001
    assert await query(dut, 0x20) & 0x1000
    await write(dut, 0x41, 4)
    assert await query(dut, 0x20) & 0x1000 == 0
    await upload(dut, 2, "drive z1\nloop: jump loop")
    await write(dut, 0x40, 4)
    assert pins(dut) & 0xffff == 0x1010


@cocotb.test()
async def flush_stale_mail(dut):
    await start(dut, PERIOD)
    await upload(dut, 3, "li r2 165\nsend r2 4\nhalt")
    await write(dut, 0x40, 8)
    assert await query(dut, 0x43) & 0xf000 == 0x1000
    await write(dut, 0x42, 0)
    assert await query(dut, 0x43) & 0xf000 == 0
    await upload(dut, 0, "recv r0 8\nhalt")
    await write(dut, 0x40, 1)
    assert await query(dut, 7) == 0x8c00
