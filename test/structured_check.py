# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Reference checks for structured program compilation.

"""Exercise high-level sources using independent packet and state oracles."""
from pathlib import Path
from random import Random
from relay import image
from router_vectors import Fixture, examples, save_examples
from structured import compile_source, programs

rng = Random(1984)
code = programs()
for key, text in code.items():
    Path("build",key+".relay").write_bytes(image(text))

stream = Path("build/structured.txt").open("w")
cases = 0


def feed(key, data, want):
    global cases
    cpu = Fixture(stream,code[key],a=data)
    for i in range(500+len(data)*200):
        cpu.tick(host=rng.randrange(7)==0,full=rng.randrange(3)==0)
        if not cpu.queues[0] and cpu.cpu.request() and cpu.cpu.request()[:2]==(0,False):
            break
    else:
        raise AssertionError((key,"blocked"))
    assert cpu.tx == [[],want],(key,cpu.tx,want)
    examples.setdefault(key,cpu.demo())
    cases += 1


def block(seq):
    data = rng.randbytes(128)
    return [1,seq,255-seq,*data,sum(data)%256]


a,b = block(1),block(2)
feed("xmodem", a + a + b + [4], [6,6,6,6])
for field in (2,3,131):
    bad = a.copy()
    bad[field] ^= 1
    feed("xmodem", bad + b + a + b + [4], [21,21,6,6,6])

for _ in range(16):
    speed = rng.randrange(64)
    def camera(n):
        body = [n,0,2,speed,0]
        return [255,*body,sum(body)%256]
    packet = camera(3)
    feed("pelco_d", camera(2)+packet[:-1]+[packet[-1]^1]+packet, [speed])

    payload = [32,64,*rng.randbytes(28)]
    frame = payload+list((65535-sum(payload)).to_bytes(2,"little"))
    bad = frame.copy()
    bad[rng.randrange(2,32)] ^= 1
    feed("ibus", bad+frame, [frame[2]])

    rom = [40,*rng.randbytes(6)]
    crc = 0
    for x in rom:
        crc ^= x
        for _ in range(8):
            crc = (crc>>1) ^ (0x8c if crc&1 else 0)
    feed("dallas_rom",rom+[crc^1]+rom+[crc],[40])

    data = [191,192,64,255,63,192,*rng.randbytes(80)]
    want, active = [],False
    for value in data:
        if value >= 192 and not active:
            want.append(value)
            active = True
        elif value < 64:
            active = False
    feed("hysteresis",data,want)

    payload = bytes([16,2,16,3])+rng.randbytes(20)
    framed = [5,16,2,*payload.replace(b"\x10",b"\x10\x10"),16,3,42]
    feed("dle",framed,list(payload))

assert examples.keys()==code.keys()
save_examples("structured")
for bad in ["import sys", "x = 256", "x = -1", "foo()", "x = foo", "a = 0\n"*65,
            "break","a=b=1","x = pins(3)","delay(2)","x = recv_b() << 8",
            "a=0\nb=0\nc=0\nd=0\ne=0\nf=0\ng=0\nh=0\na = b + (c + d)"]:
    try:
        compile_source(bad)
    except ValueError:
        continue
    raise AssertionError(bad)
# Cross-register aliasing, branch exits and an operand with a side effect.
source = compile_source("""
x = 23
while True:
    x = recv_b() - (x ^ 24)
    send_a(x)
    if x == 18:
        break
halt()
""")
peer = Fixture(stream,source,b=[33,52])
for _ in range(100):
    peer.tick()
assert peer.tx==[[18],[]] and peer.cpu.halted and list(peer.queues[1])==[52]
stream.close()
print(cases,"structured program tests")
