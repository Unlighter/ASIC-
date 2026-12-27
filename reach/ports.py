"""Reach black-box peers. No hierarchical reads or initialized SRAM."""
from pathlib import Path
import struct
import zlib

import cocotb
from cocotb.triggers import FallingEdge, ClockCycles

from test import start, control, send, image, token, data_packet, nrzi
from assemble import assemble, upload
from language import compile_source
import rivet

base = Path(__file__).resolve().parent


async def load(dut, program, options=0, entry=0):
    previous = None
    for cmd, data in upload(assemble(program), options, entry):
        result = await send(dut,cmd,data)
        if previous is not None:
            assert result == 0x5a00 + previous, (cmd, hex(result))
        previous = cmd
    assert await send(dut,0) == 0x5a43


@cocotb.test()
async def ethernet(dut):
    await start(dut,20000)
    template = bytes(6)+bytes.fromhex("0200000000fa88b5")+bytes(range(46))
    for offset in range(0,len(template),2):
        await send(dut,0x21,int.from_bytes(template[offset:offset+2],"big"))
    await send(dut,0x35,0xa500)
    await send(dut,0x36,0xff00)
    await load(dut,(base/"filter.rr").read_text(),2)
    assert await control(dut,0x30,2) == 0x5a30
    assert await control(dut,0x47,0) == 0xe040
    assert await control(dut,0x37) == 0xe030

    def dibits(body):
        wire = b"\x55"*7+b"\xd5"+body+zlib.crc32(body).to_bytes(4,"little")
        return [(x>>n)&3 for x in wire for n in range(0,8,2)]

    async def frame(value, length=60, damage=None, allow=False):
        address = bytes.fromhex("0200aa51")+value.to_bytes(2,"big")
        kind = b"\x08\x00" if damage=="type" else b"\x88\xb5"
        field = value.to_bytes(2,"big")
        body = b"\xff"*6+address+kind+field+bytes((i*23)&255 for i in range(length-16))
        incoming = dibits(body)
        if damage=="align":
            incoming.pop()
        if damage in ("crc","sfd"):
            incoming[-1 if damage=="crc" else 30] ^= 1
        await FallingEdge(dut.clk)
        for i,v in enumerate(incoming):
            dut.ui_in.value = 4 | v<<3 | 32 | (64 if damage=="error" and i==120 else 0)
            await FallingEdge(dut.clk)
            assert not int(dut.uo_out.value)&8
        dut.ui_in.value = 4
        emitted = []
        for tick in range(375):
            await FallingEdge(dut.clk)
            pins = int(dut.uo_out.value)
            if pins&8:
                assert allow and tick == 50+len(emitted), (damage, value, tick, len(emitted))
                emitted.append((pins>>1)&3)
        if allow:
            result = address+template[6:14]+field+bytes([field[0]^field[1]])+template[17:]
            assert emitted == dibits(result)
        else:
            assert not emitted

    await frame(0xa501,allow=True)
    await frame(0xa5fe)  # valid FCS, denied by firmware
    await frame(0xa401)  # hardware mask
    for damage in ("crc","align","error","type","sfd"):
        await frame(0xa503,damage=damage)
    await frame(0xa511,59)
    await frame(0xa513,1515)
    await frame(0xa515,1514,allow=True)
    await frame(0xa5ff,89,allow=True)
    assert (await control(dut,0x38))>>8 == 3
    # Change the predicate with the same digital link and reply template.
    await control(dut,0x30)
    new = compile_source((base/"even.rpy").read_text(),policy=True)
    await load(dut,new,2)
    await control(dut,0x30,2)
    for length in range(60,69):
        await frame(0xa502,length,allow=True)
        await frame(0xa503,length)
    # No grant arrives when the engine is stopped.
    await control(dut,0x44)
    await frame(0xa504)


@cocotb.test()
async def full_speed(dut):
    await start(dut,20834)
    await load(dut,compile_source((base/"report.rpy").read_text()),5)
    await send(dut,0x31,0xff7e)
    assert await control(dut,0x30,1)==0x5a30
    ack = b"\xd2"
    address = 0
    await FallingEdge(dut.clk)

    async def put(level, width):
        dut.ui_in.value = 4 | level<<3
        await ClockCycles(dut.clk,width)
        await FallingEdge(dut.clk)

    def encode(data, stuff=True):
        return [3-x if x else 0 for x in nrzi(data,stuff)[::16]]

    async def host(packet, reply=None, stuff=True, shift=0):
        for i,x in enumerate(encode(packet,stuff)):
            await put(x,4+(shift if i==12 else 0))
        for wait in range(48):
            if int(dut.uo_out.value)&8:
                break
            await FallingEdge(dut.clk)
        if reply is None:
            assert wait==47 and not int(dut.uo_out.value)&8,packet
            return
        assert 8<=wait+4<=28,(packet,wait)
        for x in encode(reply):
            for _ in range(4):
                assert (int(dut.uo_out.value)>>1)&7 == x+4,(packet,reply,x)
                await FallingEdge(dut.clk)
        assert not int(dut.uo_out.value)&8
        await put(2,12)

    async def setup(request,value,size):
        await host(token(0x2d,address))
        await host(data_packet(struct.pack("<HHHH",request,value,0,size),False),ack)

    async def read(request,value,data):
        await setup(request,value,255)
        for i in range(0,len(data),8):
            await host(token(0x69,address),data_packet(data[i:i+8],i%16==0))
            await host(ack)
        await host(token(0xe1,address))
        await host(data_packet(),ack)

    await put(0,160)
    await put(2,18)
    device = bytes.fromhex("12011001000000087eff0100000100000001")
    config = bytes.fromhex("090222000101008019 090400000103000000 092111010001221500 0705810308000a")
    report = bytes.fromhex("0600ff0901a101150026ff007508950109028102c0")
    await read(0x0680,256,device)
    await setup(0x0500,63,0)
    await host(token(0x69,0),data_packet())
    await host(token(0x69,63))
    await host(token(0x69,0),data_packet())
    await host(ack)
    address = 63
    await host(token(0x69,0))
    await read(0x0680,512,config)
    await setup(0x0900,1,0)
    await host(token(0x69,address),data_packet())
    await host(ack)
    assert int(dut.uo_out.value)&16
    await read(0x0681,0x2200,report)
    poll = token(0x69,address,1)
    await host(poll[:-1]+bytes([poll[-1]^8]))
    await host(poll,stuff=False)
    dut.uio_in.value = 0x5a
    await host(poll,data_packet(b"\xff",False),shift=1)
    dut.uio_in.value = 0x36
    await host(poll,data_packet(b"\xff",False),shift=-1)
    await host(ack)
    await host(poll,data_packet(b"\x93"))
    await host(ack)
    await put(0,160)
    await put(2,20)
    assert not int(dut.uo_out.value)&16
    await host(poll)


@cocotb.test()
async def program_store(dut):
    await start(dut)
    assert await control(dut,0x43) == 0xe040
    assert await control(dut,0x42) == 0xe040
    await send(dut,0x41,1)
    assert await control(dut,0x43)==0xe040
    assert await control(dut,0x41)==0xe040
    await send(dut,0x42,0,flip=1)
    assert await control(dut,0x46)==0
    # Exercise all four banks at non-aligned targets and fall through
    # bank boundaries. A single arithmetic error changes the published sum.
    lines = ["addi r0 1"]*1024
    lines[0] = "jump start"
    lines[249] = "start: li r1 3"
    lines[250] = "loop: addi r0 1"
    lines[1021:] = ["djnz r1 loop","publish r0","halt"]
    await load(dut,"\n".join(lines))
    await ClockCycles(dut.clk,7500)
    assert await control(dut,0x46)==1024
    assert await control(dut,0x48)==0x0909
    assert (await control(dut,0x45))&0xe000 == 0xc000
    assert await control(dut,0x41)==0xe040
    await control(dut,0x44)
    assert await control(dut,0x41)==0xe040
    assert await control(dut,0x43,1023)==0x5a43
    await load(dut,"li r2 99")
    assert (await control(dut,0x45))&0xe000 == 0xa000
    assert await control(dut,0x48,2)==99
    await control(dut,0x44)
    assert await control(dut,0x43,1)==0xe040


@cocotb.test()
async def calibrated_bridge(dut):
    """Compile a full table and visit all 256 leaves at actual lane pins."""
    from dispatch import program
    import json
    table = json.loads((base/"calibration.json").read_text())
    await start(dut)
    for lane,name in enumerate(("uart40_rx","spi0_write")):
        packed = rivet.assemble((base.parent/"firmware"/(name+".rv")).read_text()).packed()
        await image(dut,list(struct.unpack(">32H",packed[1:])),lane,packed[0])
    await load(dut,program(table))
    assert await control(dut,0x46)==775
    # The legacy Relay must stay locked out even with a fully populated store.
    for _ in range(64):
        await send(dut,0x21,0)
    assert await control(dut,0x30,3)==0xe030
    frames = []

    async def observe():
        old = 8
        bits = []
        while True:
            await FallingEdge(dut.clk)
            assert int(dut.ui_in.value)==4 and int(dut.uio_oe.value)==0xb0
            pins = int(dut.uio_out.value)>>4
            if pins&8 and not old&8:
                assert len(bits)==8
                frames.append(sum(b<<(7-i) for i,b in enumerate(bits)))
                bits = []
            if pins&2 and not old&2:
                assert not pins&8
                bits.append(pins&1)
            old = pins

    task = cocotb.start_soon(observe())
    expected = []
    for n in range(260):
        channel, value = (n*73)&255,(n*37+3)&255
        damage = int(n>=256)
        for byte in (channel,value,channel^value^damage):
            for bit in [0]+[(byte>>j)&1 for j in range(8)]+[1]:
                await FallingEdge(dut.clk)
                dut.uio_in.value = 254|bit
                await ClockCycles(dut.clk,347)
        if not damage:
            expected.append((value+table[channel])&255)
        await ClockCycles(dut.clk,500)
        assert frames==expected,(n,frames[-3:],expected[-3:])
    task.cancel()
    assert await control(dut,0x86)==0xe006
    assert await control(dut,0x06)==0xe006


@cocotb.test()
async def controller(dut):
    """Exercise the unmodified MicroPython driver at the SPI pins."""
    from cocotb.task import bridge, resume
    from host import Port
    from loader import qualify
    from sweep import program
    from test import encode

    await start(dut)
    selected = False

    def select(level):
        nonlocal selected
        selected = not level

    class SPI:
        @resume
        async def write_readinto(self, tx, rx):
            assert selected and len(tx)==4
            data = int.from_bytes(tx[1:3],"big")
            assert encode(tx[0],data)==int.from_bytes(tx,"big")
            reply = await send(dut,tx[0],data)
            rx[:2] = reply.to_bytes(2,"big")

    device = Port(SPI(),select,lambda us: None)
    blob = struct.pack(">1024I", *assemble(program()))
    rows = await bridge(qualify)(device,blob)
    assert rows==[(i*4,i^165) for i in range(256)]
    assert not selected
