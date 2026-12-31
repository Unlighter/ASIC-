# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Independent byte-stream test vectors.

"""Generate positive and negative checks independently of the assembler."""
from functools import reduce
from operator import xor
from pathlib import Path
from random import Random
from router_vectors import Fixture, examples, save_examples

rng = Random(247019)
file = Path("build/packets.txt").open("w")
seen = set()
trials = 0


def program(name):
    seen.add(name)
    return Path(f"examples/filters/{name}.rr").read_text()


def feed(name, data, expected, count=None):
    """Stall both ports independently. Observe the complete output stream."""
    global trials
    trials += 1
    f = Fixture(file,program(name),a=data)
    for i in range(500+len(data)*250):
        f.tick(host=rng.randrange(7)==0, full=rng.randrange(3)==0)
        if not f.queues[0] and f.cpu.request() and f.cpu.request()[:2] == (0,False):
            break
    else:
        raise AssertionError((name,"did not return to input"))
    assert f.tx == [[],list(expected)], (name,f.tx,expected)
    if expected and (name not in examples or len(data)<len(examples[name]["input"][0])):
        examples[name]=f.demo()
    if count is not None:
        assert f.cpu.pads == count%16, (name,f.cpu.pads,count)


def checked(name,packet,output):
    # The first checksum is wrong. The next valid frame must still work.
    bad = [*packet[:-1],packet[-1]^1]
    feed(name,bad+list(packet),output)


def modbus(data):
    crc = 65535
    for v in data:
        crc ^= v
        for _ in range(8):
            crc = (crc>>1) ^ (0xa001 if crc&1 else 0)
    return [*data,crc%256,crc>>8]


def crc8(data, poly):
    r = 0
    for v in data:
        r ^= v
        for _ in range(8):
            r = (r*2 ^ (poly if r&128 else 0))%256
    return r


assert modbus(b"123456789")[-2:] == [0x37,0x4b]
assert crc8(b"123456789",0xd5) == 0xbc
for n in (0,1,2,7,23,60):
    data = list(rng.randbytes(n))
    header = [1,3,n,255-n,0,1]
    checked("modbus_rtu",modbus(header),header[2:4])
    for index in (0,1,4,5):
        v = header.copy()
        v[index] ^= 128
        feed("modbus_rtu",modbus(v),[])
    ubx = [1,7,n,0,*data]
    a = b = 0
    for v in ubx:
        a = (a+v)%256
        b = (b+a)%256
    checked("ubx",[181,98,*ubx,a,b],[1,7])
    checked("xbee",[126,0,n+1,0x90,*data,(255-0x90-sum(data))%256],[0x90])
    checked("crsf",[200,n+2,0x16,*data,crc8([0x16,*data],0xd5)],[0x16])
    checked("ant",[164,n,78,*data,reduce(xor,data,164^n^78)],[78])
    checked("msp",[36,77,60,n,101,*data,reduce(xor,data,101^n)],[101])
    tf = [89,89,*rng.randbytes(6)]
    checked("tfmini",tf+[sum(tf)%256],tf[2:4])
    sbus = [15,*rng.randbytes(22)]
    feed("sbus",sbus+[8,0]+sbus+[4,0]+sbus+[0,0],[sbus[1],sbus[2]&7])

for body in (b"GPRMC,123519,A,4807.038,N,01131.000,E,022.4,084.4,230394,003.1,W",
             b"GPGGA,000001", b"GPVTG,12.0,T"):
    check = reduce(xor,body)
    def sentence(x):
        return b"$"+body+b"*%02X\r\n" % x
    feed("nmea",sentence(check^1)+sentence(check),[check])

feed("bridge",[49,18,35,3,129,131,112,66,50],[67,178],2)
feed("slip",[192,42,219,220,219,221,192,192,3,192],[42,192,219,3],2)
feed("slip",[219,10,5,192,2,192],[2],1)
feed("midi",[144,60,248,81,62,0,128,64,117,145,20,20],[60,81,62,0,64,0])
feed("cobs",[1,0,2,41,3,42,43,0],[41,0,42,43],2)
feed("cobs",[255]+[17]*254+[1,0],[17]*254,1)
for n in (0,1,2,7,23,60):
    data = list(rng.randbytes(26))
    p = [66,77,0,28,*data]
    checked("pms5003",p+list(sum(p).to_bytes(2,"big")),p[12:14])
    # CRC-8/MAXIM residue for the DS18B20 scratchpad.
    def dallas(block):
        r = 0
        for v in block:
            r ^= v
            for _ in range(8):
                r = (r>>1)^(140 if r&1 else 0)
        return r
    assert dallas(b"123456789")==0xa1
    checked("ds18b20",data[:8]+[dallas(data[:8])],data[:2])
    if n<60:
        pid = n | ((n&0x17).bit_count()%2)<<6 | (1-(n&0x3a).bit_count()%2)<<7
        p = [pid,*data[:2]]
        c = sum(p)
        while c>255:
            c -= 255
        checked("lin",p+[255-c],data[:2])
        feed("lin",[pid^128,*data[:2],255-c],[])
    payload = [255,3,126,125,*data[:n]]
    r = 65535
    for v in payload:
        r ^= v
        for _ in range(8):
            r = (r>>1)^(0x8408 if r&1 else 0)
    def hdlc(fcs):
        body = payload + list(fcs.to_bytes(2,"little"))
        return [126]+[v for x in body for v in ([125,x^32] if x in (125,126) else [x])]+[126]
    feed("hdlc",hdlc(r^65534)+hdlc(r^65535),payload[:2])
file.close()
print(trials,"stream cases across",len(seen),"programs")

save_examples("packets")
