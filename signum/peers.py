# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - External peers for the SPI and station pin tests.

"""Pin-only tests. No simulator memory access or instruction injection."""
import os
import cocotb
from cocotb.triggers import ClockCycles, FallingEdge
from test import start, send
from asm import Program, assemble
from driver import load


async def query(dut, op, value=0):
    await send(dut, op, value)
    return await send(dut, 0x43)


async def write(dut, op, value=0):
    assert await query(dut, op, value) == 0x5a00 + op


async def upload(dut, n, source, peer=False):
    program = assemble(source) if isinstance(source, str) else source
    expected = None
    for op, value in load(n, program, peer):
        response = await send(dut, op, value)
        if expected is not None:
            assert response == expected
        expected = 0x5a00 + op
    assert await send(dut, 0x43) == expected


@cocotb.test()
async def capacity(dut):
    await start(dut, int(os.getenv("SIGNUM_PERIOD_PS","25000")))
    for n in range(4):
        await upload(dut, n, f"addi r0 {n+1}\n"*255 + "halt")
        assert await query(dut, n*16+5) == 256
        assert await query(dut, n*16+2) == 0xe001
    await write(dut, 0x40, 15)
    assert await query(dut, 0x43) == 0xf0
    for n in range(4):
        assert await query(dut, n*16+6) == 255-n
        assert await query(dut, n*16+10) == 0


@cocotb.test()
async def isolation(dut):
    await start(dut, int(os.getenv("SIGNUM_PERIOD_PS","25000")))
    await upload(dut, 0, "drive 10\nmark 1\nloop: jump loop")
    for error in (dict(length=31), dict(length=33), dict(flip=128)):
        await send(dut, 0x40, 1, **error)
        assert await send(dut, 0x43) == 0xe0ff
    await write(dut, 0x12, 0)
    assert await query(dut, 0x40, 3) == 0xe040
    assert int(dut.uio_oe.value) == 0
    await write(dut, 0x40, 1)
    for op in (1, 2, 3, 4, 11):
        assert await query(dut, op, 1) == 0xe001
    assert await query(dut, 0x42) == 0xe040
    await upload(dut, 1, """.trap rescue
        drive 11
        wait 0 0 4
        halt
        rescue: read r0 cause
        recv r1 3
        halt""")
    await write(dut, 0x40, 2)
    assert await query(dut, 0x16) == 0x8e
    assert await query(dut, 0x17) == 0x8c04
    assert await query(dut, 0x1a) == 0x200
    assert int(dut.uio_oe.value) == 3
    assert int(dut.uio_out.value) == 2
    await upload(dut, 2, "li r0 42")
    await upload(dut, 3, Program((31 << 27,), 0, 255))
    await write(dut, 0x40, 12)
    assert await query(dut, 0x27) == 0x101
    assert await query(dut, 0x37) == 0x200
    await upload(dut, 2, ".trap retry\nagain: alarm 9\nretry: recover again")
    await write(dut, 0x40, 4)
    assert await query(dut, 0x2a) == 0xff00
    assert int(dut.uio_oe.value) == 3
    dut.ena.value = 0
    await FallingEdge(dut.clk)
    assert int(dut.uio_oe.value) == 0


@cocotb.test()
async def delegated_boot(dut):
    await start(dut, int(os.getenv("SIGNUM_PERIOD_PS","25000")))
    target = assemble(".entry boot\nhalt\nboot: li r5 93\ndrive z1\nloop: jump loop")
    loader = ""
    for word in target.words:
        for i, value in enumerate(word.to_bytes(4, "little")):
            loader += f"li r{i} {value}\n"
        loader += "stage 8\n"
    await upload(dut, 3, loader+"handoff 8\nhalt")
    await write(dut, 0x40, 8)
    assert await query(dut, 0x37) == 0x9c04
    assert await query(dut, 5) == 0
    await upload(dut, 0, target, peer=True)
    assert await query(dut, 2) == 0xe001
    await write(dut, 0x40, 8)
    assert await query(dut, 6, 5) == 93
    assert int(dut.uio_oe.value) == 1
    assert await query(dut, 0x43) & 15 == 1
    await write(dut, 0x41, 1)
    await upload(dut, 0, target, peer=True)
    await upload(dut, 3, "stage 2\nhandoff 2\nhalt")
    await write(dut, 0x40, 8)
    assert await query(dut, 0x37) == 0x9d01
    assert await query(dut, 0x40, 1) == 0xe040
    await write(dut, 0x41, 1)
    assert await query(dut, 5) == 0


@cocotb.test()
async def uart_to_spi(dut):
    from pathlib import Path
    await start(dut, int(os.getenv("SIGNUM_PERIOD_PS","25000")))
    for n, name in enumerate(("uart", "filter", "spi", "receipt")):
        await upload(dut, n, (Path(__file__).parent/"examples"/(name+".w")).read_text())
    await write(dut, 0x40, 15)
    got, edges = [], []

    async def read_spi():
        prior, selected = False, False
        while True:
            await FallingEdge(dut.clk)
            cs = bool(int(dut.uo_out.value) & 8)
            pads = int(dut.uio_out.value)
            clk = bool(pads & 32)
            if cs:
                assert int(dut.uio_oe.value) & 48 == 48
                if clk and not prior:
                    edges.append((pads >> 4) & 1)
            if selected and not cs:
                assert len(edges) == 8
                got.append(int("".join(map(str,edges)),2))
                edges.clear()
            prior, selected = clk, cs

    reader = cocotb.start_soon(read_spi())

    async def transmit(byte, stop=1):
        for bit in [0]+[(byte >> i) & 1 for i in range(8)]+[stop]:
            dut.uio_in.value = 254 | bit
            await ClockCycles(dut.clk,40)
        dut.uio_in.value = 255
        await ClockCycles(dut.clk,100)

    await transmit(0x7e,0)
    assert not got
    for b in (0x01,0xa7,0xff,0):
        await transmit(b)
    expected = [0x5b,0xfd,0xa5,0x5a]
    assert got == expected
    assert await query(dut, 6, 1) == sum(expected)%256
    assert await query(dut, 6, 7) == 3
    assert await query(dut, 10) == 0x100
    # Change the transform between frames without restarting the UART or checksum.
    await write(dut, 0x41, 2)
    await upload(dut, 1, "again: recv r0 4096\nnot r0 r0\nsend r0 32\njump again")
    await write(dut, 0x40, 2)
    await transmit(0x06)
    assert got == expected+[249]
    assert await query(dut, 6, 1) == (sum(expected)+249)%256
    assert await query(dut, 0x43) & 15 == 15
    reader.cancel()


@cocotb.test()
async def streaming(dut):
    from stream import compile_table
    from symbols import pair
    await start(dut, int(os.getenv("SIGNUM_PERIOD_PS","25000")))
    for i, name in enumerate(("manchester","nrzi","stuff5","manchester")):
        await upload(dut, i, compile_table(pair(name)[int(i==3)]))
    await write(dut, 0x40, 15)
    bits = "11111011111111110000100010010001"
    encoded = "".join("10" if c=="1" else "01" for c in bits)
    nrzi, level = [], 0
    for c in bits*2:
        level ^= int(c=="0")
        nrzi.append(str(level))
    stuffed = (bits*2).replace("11111","111110")
    # Feed the decoder one corrupted pair followed by valid pairs.
    decoder = "11"+encoded[2:]
    streams = (bits*2, "".join(nrzi), stuffed, decoder)
    output = ["","","",""]
    await FallingEdge(dut.clk)
    dut.ui_in.value = 132
    await FallingEdge(dut.clk)
    for i in range(67):
        await FallingEdge(dut.clk)
        if i < 64:
            probes = int(bits[(i//2)%32]) | (int(bits[i%32]) << 1)
            # The stuffing encoder ignores one input on each inserted zero.
            probes |= int(stuffed[i]) << 2 | int(decoder[i]) << 3
            dut.ui_in.value = 132 | probes << 3
        if i >= 3:
            assert int(dut.uo_out.value) & 30 == 30
            value = int(dut.uio_out.value)
            oe = int(dut.uio_oe.value)
            for n in range(4):
                drive = (oe >> (2*n)) & 3
                assert drive in (0,3)
                output[n] += "z" if drive==0 else "01!?"[(value >> (2*n)) & 3]
    assert output[0] == encoded, (output[0],encoded)
    assert output[1] == streams[1]
    assert output[2] == stuffed[:64]
    assert output[3] == "z!"+"".join("z"+b for b in bits[1:])


@cocotb.test()
async def crc_stream(dut):
    import zlib
    await start(dut, int(os.getenv("SIGNUM_PERIOD_PS","25000")))
    payload = b"123456789"
    bits = [(b >> i) & 1 for b in payload for i in range(8)]
    code = [".poly 0x04c11db7", ".seed 0xffffffff", "arm: fork 3 arm begin","begin: mark 1"]
    for i in range(len(bits)):
        code.append(f"b{i}: sample 2 zz zz b{i+1} b{i+1}")
    await upload(dut, 0, "\n".join(code+[f"b{len(bits)}: halt"]))
    await write(dut, 0x40, 1)
    await FallingEdge(dut.clk)
    dut.ui_in.value = 132
    await FallingEdge(dut.clk)
    await FallingEdge(dut.clk)
    for bit in bits:
        dut.ui_in.value = 132 | bit << 3
        await FallingEdge(dut.clk)
    await ClockCycles(dut.clk, 8)
    raw = await query(dut, 8) | (await query(dut, 9) << 16)
    assert int(f"{raw:032b}"[::-1],2)^0xffffffff == zlib.crc32(payload)


@cocotb.test()
async def continuous_block(dut):
    """Decode an entire 192-frame block alongside a controller poll."""
    from pathlib import Path
    from spdif import source
    await start(dut,40690)
    await upload(dut, 0, source())
    await upload(dut, 1, (Path(__file__).parent/"examples/controller.w").read_text())
    await upload(dut, 2, "delay 3000\nrecv r0 4096\nrecv r1 4096\nhalt")
    await send(dut,0x40,7)
    # send() has a fixed SPI recovery interval. Restart under a common
    # trigger to measure the very first edge of the transmitted block.
    await write(dut,0x41,7)
    await write(dut,0x42)
    launch = cocotb.start_soon(send(dut,0x40,7))
    for _ in range(400):
        await FallingEdge(dut.clk)
        if int(dut.uio_oe.value)&1:
            break
    else:
        raise AssertionError("missing start")
    line = []
    falling = []
    rising = []
    latch = []
    prior = 0
    buttons = 0x9520
    for tick in range(192*2*64*4+32):
        pins = int(dut.uio_out.value)
        assert int(dut.uio_oe.value)&13 == 13
        line.append(pins&1)
        if tick<5500:
            if pins&8:
                latch.append(tick)
            if prior&4 and not pins&4:
                falling.append(tick)
            if not prior&4 and pins&4 and tick:
                rising.append(tick)
            if len(rising)<16:
                bit = 1-(buttons>>(15-len(rising))&1)
                dut.ui_in.value = 4 | bit<<4
            prior = pins
        await FallingEdge(dut.clk)
    await launch
    assert latch==list(range(295))
    assert len(falling)==len(rising)==16
    assert all(b-a==147 for a,b in zip(falling,rising))
    assert all(146<=b-a<=148 for a,b in zip(rising,falling[1:]))
    assert await query(dut,0x26,0)==buttons>>8
    assert await query(dut,0x26,1)==buttons&255
    # An independent decoder observes constant halves, all transitions,
    # PCM silence, V/U/C/P bits, alternating channels and the next block.
    assert all(line[i:i+4]==[line[i]]*4 for i in range(0,len(line),4))
    cells = line[::4]
    status = [0,0]
    for frame in range(192):
        for channel in range(2):
            offset = (2*frame+channel)*64
            sub = cells[offset:offset+64]
            preamble = int("".join(map(str,sub[:8])),2)
            assert preamble==(0xe4 if channel else 0xe2 if frame else 0xe8)
            bits = []
            for k in range(8,64,2):
                assert sub[k-1]!=sub[k]
                bits.append(sub[k]^sub[k+1])
            assert bits[:26]==[0]*26 and sum(bits)%2==0
            status[channel] |= bits[26]<<frame
    assert status==[2<<24,2<<24]
    assert cells[-8:]==[1,1,1,0,1,0,0,0]
