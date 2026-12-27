"""Pin-only tests. No simulator memory access or instruction injection."""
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
    await start(dut)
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
    await start(dut)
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
    await start(dut)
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
