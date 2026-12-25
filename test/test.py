"""Black-box exercises shared by RTL and the Tiny Tapeout gate job."""
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge


def encode(op, arg):
    header = bytes([op, arg >> 8, arg & 255])
    check = 0
    for byte in header:
        check ^= byte
        for _ in range(8):
            check = ((check << 1) ^ (7 if check & 128 else 0)) & 255
    return (int.from_bytes(header, "big") << 8) | check


async def start(dut):
    dut.ena.value = 1
    dut.rst_n.value = 0
    dut.ui_in.value = 4
    dut.uio_in.value = 255
    cocotb.start_soon(Clock(dut.clk, 25, unit="ns").start())
    await ClockCycles(dut.clk, 12)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 12)


async def send(dut, op, arg=0, flip=0, length=32):
    packet = encode(op, arg) ^ flip
    result = 0
    for i in reversed(range(length)):
        bit = (packet >> i) & 1
        dut.ui_in.value = bit
        await ClockCycles(dut.clk, 5)
        await FallingEdge(dut.clk)
        result = result * 2 + (int(dut.uo_out.value) & 1)
        dut.ui_in.value = 2 | bit
        await ClockCycles(dut.clk, 5)
        await FallingEdge(dut.clk)
    dut.ui_in.value = 0
    await ClockCycles(dut.clk, 5)
    dut.ui_in.value = 4
    await ClockCycles(dut.clk, 6)
    return result >> 16


async def image(dut, words, lane=0, od=0):
    base = lane << 7
    await send(dut, base + 1)
    for i, ins in enumerate(words + [0] * (32 - len(words))):
        reply = await send(dut, base + 2, ins)
        assert reply == (0x5a01 if not i else i - 1)
    assert await send(dut, base + 3, od) == 31
    assert await send(dut, base) == 0x5a03


@cocotb.test()
async def load_exchange_and_isolation(dut):
    await start(dut)
    assert int(dut.uio_oe.value) == 0
    assert await send(dut, 1) == 0x5249
    await send(dut, 3)
    assert await send(dut, 0) == 0xe004
    for args in ({"length": 31}, {"length": 33}, {"flip": 32}):
        await send(dut, 5, 123, **args)
        assert await send(dut, 0) == 0xe0ff
    assert (await send(dut, 0) & 15) == 0
    # Arm a transmitter that waits at a driven idle level.
    await image(dut, [0x111, 0x1010, 0xf000])
    await image(dut, [0x133, 0xf000], 1, od=2)
    assert int(dut.uio_oe.value) == 0x11
    assert int(dut.uio_out.value) == 0x11
    # Replace A with an autonomous sampler. Stop admitting at four.
    await image(dut, [0x200, 0x6000, 0xb000])
    assert int(dut.uio_oe.value) == 0x10
    assert int(dut.uo_out.value) & 0x7e == 0x0e
    await send(dut, 6)
    assert await send(dut, 0) == 0x0201
    # A cannot release B even on a failed predicate.
    await image(dut, [0x11, 0x4000, 0xf000])
    await send(dut, 7)
    assert await send(dut, 0) == 0x1f4
    assert int(dut.uio_oe.value) == 0x10
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 4)
    assert int(dut.uio_oe.value) == 0


@cocotb.test()
async def live_exchange(dut):
    """One lane runs throughout an upload. The other changes mid-loop."""
    await start(dut)
    # Ten clocks per period. P0 is light, P1 is its complement.
    await image(dut, [0x32, 0x1431, 0x1232, 0xf000])
    # B stays high throughout a long bounded loop.
    await image(dut, [0x111, 0x700a, 0x2fff, 0x8002, 0xf000], 1)
    await send(dut, 0x85, 7)

    async def monitor():
        for k in range(15000):
            await FallingEdge(dut.clk)
            value = int(dut.uio_out.value)
            assert value & 3 in (1, 2)
            assert int(dut.uio_oe.value) == 0x13
            assert value & 16
            if k == 0:
                initial = value
            if k % 10 == 0:
                assert value == initial
            if k % 10 == 5:
                assert value ^ initial == 3

    task = cocotb.start_soon(monitor())
    await image(dut, [0x110, 0xf000], 1)
    await send(dut, 0x80)
    assert await send(dut, 0x80) & 0x4000
    await task
    await ClockCycles(dut.clk, 28000)
    await send(dut, 0x89)
    assert await send(dut, 0x80) == 0x200
    assert int(dut.uio_oe.value) == 0x13
    assert int(dut.uio_out.value) & 16 == 0


@cocotb.test()
async def loopback_and_crc(dut):
    """Use the exact binary programs and jumper described in docs/bench.md."""
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "tools"))
    from rivet import assemble

    await start(dut)
    for bit in range(32):
        await send(dut, 5, 0xa6, flip=1 << bit)
        assert await send(dut, 0) == 0xe0ff
    assert await send(dut, 0) == 0
    await send(dut, 128)
    assert await send(dut, 0) == 0

    for idx, name in enumerate(["uart_tx", "uart_rx"]):
        program = assemble((root / "firmware" / (name + ".rv")).read_text())
        await image(dut, list(program.words), idx, program.od)

    async def jumper():
        while True:
            await FallingEdge(dut.clk)
            assert int(dut.uio_oe.value) == 1
            tx = int(dut.uio_out.value) & 1
            dut.uio_in.value = 0xef | (tx << 4)

    cable = cocotb.start_soon(jumper())
    for byte in [0xa6, 0x00, 0xff, 0x81]:
        await send(dut, 5, byte)
        assert await send(dut, 0) == 0x5a05
        await ClockCycles(dut.clk, 2200)
        await send(dut, 0x86)
        assert await send(dut, 0) == (0x100 | byte)
        assert int(dut.uo_out.value) & 0x60 == 0
    cable.cancel()
    # Replace the loopback by an external break. A low stop must never
    # publish the accumulated byte. Check the fault at RX PC 8 instead.
    dut.uio_in.value = 0xef
    await ClockCycles(dut.clk, 2400)
    await send(dut, 0x86)
    assert await send(dut, 0x87) == 0xe006
    assert await send(dut, 0) == 0x08e4
    # A new reset invalidates all code and queue state.
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 10)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 10)
    assert await send(dut, 128) == 0x5249
    assert await send(dut, 0) == 0
    assert await send(dut, 0) == 0
    assert int(dut.uio_oe.value) == 0


async def control(dut, op, arg=0):
    await send(dut, op, arg)
    return await send(dut, 0)


async def probe(dut, samples, tail):
    """Sample outputs on falling edges after each of two input registers."""
    await FallingEdge(dut.clk)
    out = []
    for i in range(len(samples) + tail):
        dut.ui_in.value = 4 | ((128 | samples[i] << 3) if i < len(samples) else 0)
        await FallingEdge(dut.clk)
        out.append((int(dut.uo_out.value) >> 1) & 15)
    return out


@cocotb.test()
async def witness_round_trip(dut):
    await start(dut)
    # Both lanes keep their pads while the observer records a four-bit bus.
    await image(dut, [0x111, 0xf000])
    await image(dut, [0x122, 0xf000], 1)
    assert await control(dut, 0x22) == 0x5a22
    request = [3, 3, 4, 7, 7, 7, 7, 0]
    await probe(dut, request, 8)
    assert await control(dut, 0x26) == 4
    for row, word in enumerate([0x3001, 0x4000, 0x7003, 0x0000]):
        assert await control(dut, 0x25, row) == word
    assert await control(dut, 0x23) == 0x5a23
    out = await probe(dut, [15], 16)
    assert out == [0]*3 + request + [0]*6, out
    for i, word in enumerate([0xc002, 0xb000, 0x5001]):
        assert await control(dut, 0x21, word) == i+4
    assert await control(dut, 0x24, 0xf084) == 0x5a24
    for _ in range(2):
        out = await probe(dut, request, 14)
        assert out == [0]*11 + [12]*3 + [11, 5, 5] + [0]*5, out
    assert await control(dut, 0x2a) == 2
    for bad, reason in [(request[:5]+[6]+request[6:], 2),
                        (request[:-1], 3), (request+[0], 4)]:
        await control(dut, 0x29)
        assert await control(dut, 0x24, 0xf004) == 0x5a24
        assert not any(await probe(dut, bad, 15))
        assert (await control(dut, 0x26) >> 9) & 7 == reason
        assert await control(dut, 0x2a) == 0
        if reason == 2:
            assert await control(dut, 0x27) == 0x276
            assert await control(dut, 0x28) == 2
    assert int(dut.uio_oe.value) == 0x21
    assert int(dut.uio_out.value) == 0x21


@cocotb.test()
async def witness_limits(dut):
    await start(dut)
    assert await control(dut, 0x23) == 0xe023
    assert await control(dut, 0x22) == 0x5a22
    await probe(dut, [9]*4097, 6)
    assert await control(dut, 0x25, 0) == 0x9fff
    assert await control(dut, 0x25, 1) == 0x9000
    for n in (64, 65):
        await control(dut, 0x22)
        await probe(dut, [i & 15 for i in range(n)], 8)
        status = await control(dut, 0x26)
        assert (status & 127) == 64
        assert (status >> 9) & 7 == n - 64
        assert await control(dut, 0x25, 63) == 0xf000
        assert await control(dut, 0x21) == 0xe021
    assert await control(dut, 0x23) == 0xe023
    assert await control(dut, 0x20) == 0x5a20
    assert await control(dut, 0x26) == 0
