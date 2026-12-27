"""Load B through UART, using only a passive three-wire SPI loopback."""
from pathlib import Path
from struct import unpack
import sys
import cocotb
from cocotb.triggers import ClockCycles, FallingEdge
from test import start, image, send, control, encode

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"tools"))
import serial_load
import relay
import rivet


@cocotb.test()
async def update(dut):
    await start(dut)
    for lane,source in enumerate(((root/"field/rx.rv").read_text(),"gate tx z1zz\nend\n")):
        bank = rivet.assemble(source).packed()
        await image(dut,list(unpack(">32H",bank[1:])),lane,bank[0])
    program = relay.image((root/"field/load.rr").read_text())
    await send(dut,0x20)
    for word in unpack(">64H",program):
        await send(dut,0x21,word)
    assert await control(dut,0x30,3)==0x5a30
    assert int(dut.uio_oe.value)==64
    captured = []

    async def jumper():
        old = 4
        bits = []
        while True:
            await FallingEdge(dut.clk)
            pins = int(dut.uo_out.value)>>1 & 7
            dut.ui_in.value = pins
            if not pins&4 and pins&2 and not old&2:
                bits.append(pins&1)
            if pins&4 and not old&4:
                assert len(bits)==32
                captured.append(int("".join(map(str,bits)),2))
                bits = []
            old = pins

    task = cocotb.start_soon(jumper())
    stream = serial_load.encode((root/"firmware/uart_transform.rv").read_text())
    expect = [encode(0x81,0)]
    for i in range(1,len(stream),3):
        expect.append(encode(0x82,int.from_bytes(stream[i:i+2],"big")))
    expect.append(encode(0x83,0))
    for damaged in (True,False):
        message = bytearray(stream)
        if damaged:
            message[3+3*17] ^= 1
        for x in message:
            for b in [0]+[x>>i&1 for i in range(8)]+[1]:
                dut.uio_in.value = 254|b
                await ClockCycles(dut.clk,40)
        await ClockCycles(dut.clk,1600)
        frames = expect.copy()
        if damaged:
            frames[18] ^= 1
        assert captured==frames,(len(captured),captured[:2])
        captured.clear()
        assert int(dut.uo_out.value)&16
        assert int(dut.uio_oe.value)==(64 if damaged else 32)

    # Only lane B changed. Ask its new program to transform a byte.
    async def answer():
        for _ in range(5000):
            await FallingEdge(dut.clk)
            if not int(dut.uio_out.value)&32:
                break
        else:
            raise AssertionError("new program did not answer")
        await ClockCycles(dut.clk,173)
        for b in [0]+[((0x35+1)^0xa5)>>i&1 for i in range(8)]+[1]:
            assert (int(dut.uio_out.value)>>5)&1==b
            await ClockCycles(dut.clk,347)

    peer = cocotb.start_soon(answer())
    for bit in [0]+[0x35>>i&1 for i in range(8)]+[1]:
        dut.uio_in.value = 239 | (bit<<4)
        await ClockCycles(dut.clk,347)
    await peer
    task.cancel()
    assert not captured
    assert (await control(dut,0x89))>>8==2
    assert (await control(dut,0x09))>>8==1
