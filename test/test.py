"""Black-box exercises shared by RTL and the Tiny Tapeout gate job."""
import os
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


async def start(dut, period_ps=25000):
    dut.ena.value = 1
    dut.rst_n.value = 0
    dut.ui_in.value = 4
    dut.uio_in.value = 255
    cocotb.start_soon(Clock(dut.clk, period_ps, unit="ps").start())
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


@cocotb.test()
async def i2c_fixture(dut):
    """Join the two OD ports and run a second exchange under the recorder."""
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "tools"))
    from rivet import assemble
    from witness import encode as compress

    await start(dut)
    for i, name in enumerate(("i2c_write", "i2c_target")):
        prog = assemble((root / "firmware" / (name + ".rv")).read_text())
        await image(dut, list(prog.words), i, prog.od)

    async def bus():
        # Open-drain wiring with ideal pull-ups. On the second pass route
        # both bus levels to the recorder while CS is high.
        reading = False
        while True:
            await FallingEdge(dut.clk)
            oe = int(dut.uio_oe.value)
            assert not (int(dut.uio_out.value) & oe & 0x33)
            pins = 3 & ~(oe | (oe >> 4))
            dut.uio_in.value = 0xcc | pins | (pins << 4)
            if observe and pins != 3:
                reading = True
            if reading:
                trace.append(pins)
                dut.ui_in.value = 132 | (pins << 3)
                if len(trace) > 2200:
                    dut.ui_in.value = 4
                    return

    trace, observe = [], False
    cable = cocotb.start_soon(bus())
    await control(dut, 0x85, 0xa0)
    await control(dut, 5, 0xa0)
    await ClockCycles(dut.clk, 2400)
    assert await control(dut, 6) == 0x100
    assert await control(dut, 0x86) == 0x136
    # A complete exchange fits one recording. Start observing just before
    # the end of the PUSH command so SPI and sample inputs never contend.
    assert await control(dut, 0x22) == 0x5a22
    assert await control(dut, 0x85, 0xa0) == 0x5a05
    observe = True
    await send(dut, 5, 0xa0)
    await ClockCycles(dut.clk, 2400)
    assert cable.done() and len(trace) == 2201
    await cable
    words = compress(trace[:-1])
    stored = (root / "examples/i2c.hex").read_text()
    assert words == [int(w, 16) for w in stored.split()]
    assert await control(dut, 0x26) == len(words)
    for i, word in enumerate(words):
        assert await control(dut, 0x25, i) == word
    sampled = [b & 1 for a,b in zip(trace,trace[1:]) if a < 2 <= b]
    bits = "".join(map(str,sampled))
    assert bits == "10100000" + "0" + "00110110" + "0" + "0"
    assert await control(dut, 6) == 0x100
    assert await control(dut, 0x86) == 0x136

    # Append an eight-clock marker without reloading the recorded request.
    # Send the identical transaction again. This time the comparator owns
    # the four outputs, so the host may read lane flags over SPI only.
    async def observe_marker():
        await cable
        output = []
        for _ in range(16):
            await FallingEdge(dut.clk)
            output.append((int(dut.uo_out.value) >> 1) & 15)
        return output

    assert await control(dut, 0x21, 0x8007) == len(words)
    assert await control(dut, 0x24, 0x3000 | len(words)) == 0x5a24
    observe = False
    trace.clear()
    cable = cocotb.start_soon(bus())
    markers = cocotb.start_soon(observe_marker())
    await control(dut, 0x85, 0xa0)
    observe = True
    await send(dut, 5, 0xa0)
    await ClockCycles(dut.clk, 2400)
    assert cable.done()
    await cable
    assert markers.result() == [0]*3 + [8]*8 + [0]*5
    assert await control(dut, 0x2a) == 1
    assert await control(dut, 6) == 0x100
    assert await control(dut, 0x86) == 0x136


def crc_field(bits, width, polynomial):
    mask = (1 << width) - 1
    reg = mask
    for bit in bits:
        reg = (reg >> 1) ^ (polynomial if (reg ^ bit) & 1 else 0)
    return reg ^ mask


def serial_octets(data):
    return [byte >> i & 1 for byte in data for i in range(8)]


def token(pid, addr, ep=0):
    field = addr + 128*ep
    check = crc_field(serial_octets(field.to_bytes(2, "little"))[:11], 5, 20)
    return bytes([pid]) + (field + check*2048).to_bytes(2, "little")


def data_packet(data=b"", odd=True):
    check = crc_field(serial_octets(data), 16, 0xa001)
    return bytes([0x4b if odd else 0xc3]) + data + check.to_bytes(2, "little")


def nrzi(packet, stuff=True):
    out, state, ones = [], 1, 0
    for bit in serial_octets(b"\x80" + packet):
        if bit:
            ones += 1
        else:
            state ^= 3
            ones = 0
        out.extend([state]*16)
        if ones == 6 and stuff:
            state ^= 3
            ones = 0
            out.extend([state]*16)
    return out + [0]*32 + [1]*16


@cocotb.test()
async def usb_enumeration(dut):
    """Host transcript with no SPI traffic after selecting low speed."""
    import struct
    await start(dut, 41666)
    await send(dut, 0x31, 0xff7e)
    await send(dut, 0x30, 1)
    await FallingEdge(dut.clk)
    ack = b"\xd2"
    address = 0

    async def put(symbol, count):
        dut.ui_in.value = 4 + 8*symbol
        await ClockCycles(dut.clk, count)
        await FallingEdge(dut.clk)

    async def host(packet, reply=None, stuff=True, jitter=False, drift=0):
        wire = nrzi(packet, stuff)
        for i in range(0, len(wire), 16):
            width = 16 + ((i//16 % 3)-1 if jitter else 0)
            await put(wire[i], width + (drift if i % 80 == 0 else 0))
        for wait in range(120):
            if int(dut.uo_out.value) & 8:
                break
            await FallingEdge(dut.clk)
        if reply is None:
            assert wait == 119, (packet, wait)
            return
        assert 2*16 <= wait + 16 <= 7*16, (packet, reply, wait)
        for i, symbol in enumerate(nrzi(reply)):
            actual = int(dut.uo_out.value) >> 1 & 7
            assert actual == symbol + 4, (packet, reply, i, actual, symbol)
            await FallingEdge(dut.clk)
        assert not int(dut.uo_out.value) & 8
        await put(1, 40)

    async def setup(request, value=0, size=0, selector=0):
        await host(token(0x2d, address))
        body = struct.pack("<HHHH", request, value, selector, size)
        await host(data_packet(body, False), ack)

    async def read(request, value, size, data, selector=0):
        await setup(request, value, size, selector)
        for at in range(0, len(data), 8):
            await host(token(0x69, address), data_packet(data[at:at+8], at % 16 == 0))
            await host(ack)
        await host(token(0xe1, address))
        await host(data_packet(), ack)

    await put(0, 96)
    await put(1, 64)
    device = bytes.fromhex("12011001000000087eff0100000100000001")
    config = bytes.fromhex("090222000101008019 090400000103000000 092111010001221500 0705810308000a")
    report = bytes.fromhex("0600ff0901a101150026ff007508950109028102c0")
    await read(0x0680, 256, 8, device[:8])
    await setup(0x0500, 63)
    await host(token(0x69, 0), data_packet(), jitter=True)
    await host(token(0x69, 63))
    await host(token(0x69, 0), data_packet())
    await host(ack)
    address = 63
    await host(token(0x69, 0))
    await read(0x0680, 256, 64, device)
    await read(0x0680, 512, 9, config[:9])
    await read(0x0680, 512, 255, config)
    await setup(0x0900, 1)
    await host(token(0x69, address), data_packet())
    assert not int(dut.uo_out.value) & 16
    await host(ack)
    assert int(dut.uo_out.value) & 16
    await read(0x0681, 0x2200, 255, report)
    await read(0x0880, 0, 1, b"\x01")
    poll = token(0x69, address, 1)
    if os.getenv("RIVET_EXTENDED"):
        stall = b"\x1e"
        await read(0x0681, 0x2100, 9, config[18:27])
        await read(0x0080, 0, 2, bytes(2))
        await read(0x0082, 0, 2, bytes(2), 129)
        dut.uio_in.value = 0x93
        await read(0x01a1, 256, 1, b"\x93")
        dut.uio_in.value = 0xff
        # Malformed ACK, then two successful reads at +/-1.25% drift.
        await host(ack + b"\x00")
        for drift in (-1, 1):
            await host(token(0x2d, address), drift=drift)
            await host(data_packet(struct.pack("<HHHH", 0x0880, 0, 0, 1), False),
                       ack, drift=drift)
            await host(token(0x69, address), data_packet(b"\x01"), drift=drift)
            # Lost ACK of the final IN. A legal OUT status stage terminates
            # the read. Lose its ACK too and repeat the zero length packet.
            for _ in range(2):
                await host(token(0xe1, address))
                await host(data_packet(), ack)

        await setup(0x0a21, 5 << 8)
        await host(token(0x69, address), data_packet())
        await host(ack)
        await read(0x02a1, 0, 1, b"\x05")
        for frame in [(0x0900, 1, 0, 2), (0x0500, 4, 0), (0x0900, 2, 0), (0x0a21, 1, 0),
                      (0x0080, 1, 2), (0x0880, 1, 1), (0x02a1, 2, 1),
                      (0x01a1, 0, 1), (0x0681, 0x2100, 0),
                      (0x0082, 0, 2, 128), (0x0880, 0, 1, 129)]:
            await setup(*frame)
            await host(token(0x69, address), stall)
        # A spurious status OUT cannot rescue an unsupported request.
        await host(token(0xe1, address))
        await host(data_packet(), stall)
        await host(token(0x69, address, 2), stall)
        await host(token(0x2d, address, 1))
        await host(data_packet(bytes(8), False))
        await host(token(0x2d, address))
        await host(data_packet(bytes(7), False))
        await host(token(0xe1, address, 1))
        await host(data_packet())
        await host(token(0xe1, address))
        await host(data_packet(b"x"))
        await host(token(0x2d, address))
        await host(data_packet(b"x"))
        await host(token(0x69, address), stall)
        await setup(0x0900, 0)
        await host(token(0x69, address), data_packet())
        await host(ack)
        await host(poll, stall)
        await setup(0x0900, 1)
        await host(token(0x69, address), data_packet())
        await host(ack)
        # A K following an illegal SE1 is not a start of packet.
        await put(3, 20)
        await host(poll)
    await host(poll[:-1] + bytes([poll[-1] ^ 8]))
    await host(poll, stuff=False)
    await host(poll, data_packet(b"\xff", False))
    dut.uio_in.value = 0x36
    await host(poll, data_packet(b"\xff", False))
    await host(ack)
    await host(poll, data_packet(b"\x36"))
    await host(ack)
    await host(token(0x2d, address))
    await host(data_packet(bytes(8), False)[:-1] + b"\0")
    await setup(0x55c0, 1, 2)
    await host(token(0x69, address), b"\x1e")
    await put(0, 96)
    await put(1, 64)
    assert not int(dut.uo_out.value) & 16
    await host(poll)
    address = 0
    await read(0x0680, 256, 8, device[:8])


def ethernet_wire(body):
    from zlib import crc32
    frame = b"\x55"*7 + b"\xd5" + body + crc32(body).to_bytes(4, "little")
    return [level for b in serial_octets(frame) for level in (1-b, 1-b, b, b)]


@cocotb.test()
async def manchester_filter(dut):
    await start(dut)
    assert await control(dut, 0x30, 2) == 0xe030
    request = bytes.fromhex("ffffffffffff 020000000001 88b5 a51f") + bytes(44)
    reply = request[6:12] + bytes.fromhex("020000000002 88b5") + bytes(range(46))
    wire = ethernet_wire(request)
    for i in range(0, len(reply), 2):
        await send(dut, 0x21, int.from_bytes(reply[i:i+2], "big"))
    await send(dut, 0x35, 0xa510)
    await send(dut, 0x36, 0xfff0)
    assert await control(dut, 0x30, 2) == 0x5a30
    assert await control(dut, 0x20) == 0xe030

    async def peer(samples, reason):
        await FallingEdge(dut.clk)
        for bit in samples:
            dut.ui_in.value = 20 + 8*bit
            await FallingEdge(dut.clk)
            assert not int(dut.uo_out.value) & 4
        dut.ui_in.value = 4
        for delay in range(420):
            await FallingEdge(dut.clk)
            if int(dut.uo_out.value) & 4:
                break
        if reason in (1, 6):
            assert 384 <= delay < 395, delay
            for i, bit in enumerate(ethernet_wire(reply)):
                assert int(dut.uo_out.value) >> 1 & 3 == 2 + bit, i
                await FallingEdge(dut.clk)
            assert not int(dut.uo_out.value) & 4
        else:
            assert delay == 419
        status = await control(dut, 0x38)
        assert status >> 4 & 15 == reason, (status, reason)

    await peer(wire[:106] + wire[104:106] + wire[108:], 2)
    await peer(wire[:-4], 3)
    await peer(wire[:-4] + [1-i for i in wire[-4:]], 4)
    await peer(ethernet_wire(request[:14] + b"\x00" + request[15:]), 5)
    if os.getenv("RIVET_EXTENDED"):
        await peer(ethernet_wire(request[:12] + b"\x08\x00" + request[14:]), 5)
        await peer(ethernet_wire(request[:-1]), 3)
        await peer(wire[:2] + [1-wire[2]] + wire[3:], 2)
        await peer(wire[:44] + [wire[43]]*3 + wire[44:], 2)
        # Remove a single sample immediately after a boundary transition.
        edge = next(i for i in range(260, 600, 4) if wire[i] != wire[i-1])
        await peer(wire[:edge] + wire[edge+1:], 2)
        await peer(ethernet_wire(request + bytes(96)), 1)
    await peer(wire, 1)
    # Alternating preamble has no boundary edges. Shorten one cell
    # and lengthen another, leaving the packet duration unchanged.
    await peer(wire[:21] + wire[22:45] + wire[44:], 1)
    assert await control(dut, 0x39) == 0xa51f
    assert await control(dut, 0x38) >> 8 == (3 if os.getenv("RIVET_EXTENDED") else 2)

    if os.getenv("RIVET_EXTENDED"):
        # Another valid frame arrives during the mandatory quiet interval.
        # The first reply remains queued. Only one response can be sent.
        await FallingEdge(dut.clk)
        for level in wire:
            dut.ui_in.value = 20 + 8*level
            await FallingEdge(dut.clk)
        dut.ui_in.value = 4
        await ClockCycles(dut.clk, 64)
        await peer(wire, 6)
        assert await control(dut, 0x38) >> 8 == 4
        # A two-byte predicate starting at the last byte must not include FCS.
        await send(dut, 0x30)
        await send(dut, 0x34, 59)
        await send(dut, 0x35, 0)
        await send(dut, 0x36, 0xff00)
        await send(dut, 0x30, 2)
        await peer(wire, 5)


@cocotb.test()
async def autonomous_bridge(dut):
    """Three concurrent programs, with the host silent during all nine bytes."""
    await start(dut)
    assert await control(dut, 0x30, 3) == 0xe030
    await image(dut, [0x0200,0x920a,0x20ab,0x920a,0x7008,0x2158,
                      0x6359,0x8006,0x4200,0xb000,0xf000])
    await image(dut, [0x03b8,0x7008,0xcd07,0x5007,0xc700,
                      0x680a,0xc502,0x8003,0xcf07,0xb000], 1)
    # This literal image is also a golden vector for the assembler.
    program = [0xc000,0xc200,0xc400,0x5403,0x5423,0x940b,
               0x5021,0xd100,0x2601,0x760f,0x8100,0x2801,0x8100]
    assert await control(dut, 0x20) == 0x5a20
    for i, word in enumerate(program + [0]*(64-len(program))):
        await send(dut, 0x21, word)
        if i == 62:
            assert await control(dut, 0x30, 3) == 0xe030
    assert await control(dut, 0x30, 3) == 0x5a30
    assert await control(dut, 0x20) == 0xe030
    assert await control(dut, 0x30, 2) == 0xe030
    assert await control(dut, 0x38) == 0x6c00

    frames = []

    async def decode():
        active, sck = False, 0
        while True:
            await FallingEdge(dut.clk)
            data = int(dut.uio_out.value) >> 4
            assert int(dut.uio_oe.value) == 0xb0
            if data & 8:
                if active:
                    assert len(bits) == 8
                    frames.append(sum(v << (7-i) for i, v in enumerate(bits)))
                active = False
            else:
                if not active:
                    bits = []
                if not sck and data & 2:
                    bits.append(data & 1)
                active = True
            sck = data & 2

    decoder = cocotb.start_soon(decode())
    for number, row in enumerate(((0x31,0x12,0x23), (0x03,0x81,0x83), (0x70,0x42,0x32))):
        for byte in row:
            for bit in [0] + [(byte >> i) & 1 for i in range(8)] + [1]:
                await FallingEdge(dut.clk)
                dut.uio_in.value = 0xfe | bit
                await ClockCycles(dut.clk, 347)
        await ClockCycles(dut.clk, 300)
        assert frames == ([0x43] if number < 2 else [0x43,0xb2])
        assert int(dut.uo_out.value) >> 1 == len(frames)
    decoder.cancel()
    assert await control(dut, 0x39, 3) == 2
    assert await control(dut, 0x39, 4) == 1
    assert await control(dut, 0x06) == 0xe006
    assert await control(dut, 0x86) == 0x01ff
    assert await control(dut, 0x86) == 0x01ff
    assert await control(dut, 0x86) == 0xe006
    assert await control(dut, 0x30) == 0x5a30
    assert await control(dut, 0x25) == program[0]
