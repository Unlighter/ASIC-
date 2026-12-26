"""Additional RTL-only end-to-end run using assembler products."""
from pathlib import Path
import struct
import cocotb
from cocotb.triggers import ClockCycles, FallingEdge
from test import start, image, send, control


@cocotb.test()
async def autonomous_threshold(dut):
    """Trigger a SPI write per high crossing without a host drain."""
    await start(dut)
    for lane,key in enumerate(("uart40_rx","spi0_write")):
        data = Path("../build",key+".bin").read_bytes()
        await image(dut,list(struct.unpack(">32H",data[1:])),lane,data[0])
    payload = Path("../build/hysteresis.relay").read_bytes()
    assert await control(dut,0x20)==0x5a20
    for word in struct.unpack(">64H",payload):
        await send(dut,0x21,word)
    assert await control(dut,0x30,3)==0x5a30
    # At every clock after the uploader goes idle, record CS, SCK and MOSI.
    samples = bytearray()

    async def observe():
        while True:
            await FallingEdge(dut.clk)
            assert int(dut.ui_in.value) == 4
            assert int(dut.uio_oe.value) == 0xb0
            samples.append(int(dut.uio_out.value)>>4)

    task = cocotb.start_soon(observe())
    for event in range(20):
        for value in (63,192+event,64,255):
            for bit in [0]+[(value>>i)&1 for i in range(8)]+[1]:
                await FallingEdge(dut.clk)
                dut.uio_in.value = 254|bit
                await ClockCycles(dut.clk,347)
    await ClockCycles(dut.clk,500)
    task.cancel()
    Path("../build/sustained.raw").write_bytes(samples)
    frames = []
    active = False
    for a,b in zip(samples,samples[1:]):
        if (a^b)&8:
            if b&8:
                assert active and len(bits)==8
                frames.append(sum(v<<(7-i) for i,v in enumerate(bits)))
                active = False
            else:
                active,bits = True,[]
        if not a&2 and b&2:
            assert active
            bits.append(b&1)
    assert not active and frames == list(range(192,212))
    assert int(dut.uo_out.value)>>1 == 4
    assert await control(dut,0x86) == 0xe006
    assert await control(dut,0x06) == 0xe006
