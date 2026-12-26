"""Externally delimited, clock-aligned exchanges with a silent SPI host."""
import os
from pathlib import Path
import sys
import cocotb
from test import start, send, control, probe, token, nrzi, data_packet, serial_octets, crc_field

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from burst import compile_exchange, usb, rmii


async def exercise(dut, name, sample_ps, image, request, reply, gap):
    await start(dut,sample_ps)
    words,split = compile_exchange(*image)
    assert await control(dut,32)==0x5a20
    for i,w in enumerate(words):
        answer = await send(dut,33,w)
        assert answer==(i-1 if i else 0)
    assert await send(dut,0)==len(words)-1
    assert await control(dut,36,0x3080|split)==0x5a24
    for _ in range(2):
        out = await probe(dut,request,gap+len(reply)+10)
        assert out == [0]*(len(request)+gap)+[4|v for v in reply]+[0]*10
    assert await control(dut,42)==2
    folder = Path(os.environ.get("SAMPLES","../build"))
    (folder/(name+".raw")).write_bytes(bytes(out))
    for position in (0,len(request)//2,len(request)-10,len(request)-1):
        changed = request.copy()
        changed[position] ^= 1
        assert await control(dut,41)==0x5a29
        assert await control(dut,36,0x3000|split)==0x5a24
        assert not any(await probe(dut,changed,gap+len(reply)+10))
        assert (await control(dut,38)>>9)&7 == 2
        assert await control(dut,42)==0
    dut._log.info("%s PASS, %d rows, %d request and %d response clocks, %d idle",
                  name,len(words),len(request),len(reply),gap)


@cocotb.test()
async def fs_token(dut):
    def symbols(raw):
        return [v for s in nrzi(raw)[::16] for v in [3-s if s else 0]*3]
    request = symbols(token(0x69,63,1))
    reply = symbols(data_packet(bytes([255]),False))
    await exercise(dut,"usb-fs",27778,usb(),request,reply,6)


@cocotb.test()
async def rmii_exchange(dut):
    def wire(addresses, kind):
        data = bytes.fromhex(addresses+" 88 b5")+bytes([kind])+bytes(45)
        check = crc_field(serial_octets(data),32,0xedb88320)
        raw = bytes([85]*7+[213])+data+check.to_bytes(4,"little")
        bits = serial_octets(raw)
        return [lo+2*hi for lo,hi in zip(bits[::2],bits[1::2])]
    request = wire("020000000001 020000000002",1)
    reply = wire("020000000002 020000000001",2)
    await exercise(dut,"rmii",20000,rmii(),request,reply,48)
