# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Dual-slot serial flash image builder.

"""Build a pair of flash slots for the board-side loader."""
import argparse
import struct
from pathlib import Path

from host import packet
from recognize import load as rules
from relay import image
from lane import assemble


def release():
    result = bytearray()
    for lane,name in enumerate(["uart40_rx","spi0_write"]):
        p = assemble(Path("firmware",name+".rv").read_text())
        base = lane*128
        result.extend(packet(base+1,0))
        for w in p.words:
            result.extend(packet(base+2,w))
        result.extend(packet(base+3,p.od))
    result.extend(packet(0x20,0))
    code = image(rules(Path("examples/recognize/wake.json")).source)
    for w in struct.unpack(">64H",code):
        result.extend(packet(0x21,w))
    result.extend(packet(0x30,3))
    return bytes(result)


def seal(data):
    # CRC-32/MPEG-2. The check value for 123456789 is 0x0376e6e7.
    crc = 0xffffffff
    for b in data:
        crc ^= b<<24
        for _ in range(8):
            crc = (crc<<1 ^ (0x04c11db7 if crc>>31 else 0)) & 0xffffffff
    return data+crc.to_bytes(4,"big")


def slot(target, data):
    if target not in (1,2) or len(data)%4 or not 4<=len(data)<=16384:
        raise ValueError("expected 1..4096 frames for target 1 or 2")
    for i in range(0,len(data),4):
        p = data[i:i+4]
        if packet(p[0],p[1]*256+p[2])!=p:
            raise ValueError(f"bad SPI frame at byte {i}")
    return seal(struct.pack(">2sBBI",b"RV",target,1,len(data)//4)+data)


def pair(first,second):
    return first.ljust(32768,b"\xff")+second.ljust(32768,b"\xff")


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("target",choices=["relay","signum"])
    cli.add_argument("--primary",type=Path)
    cli.add_argument("--backup",type=Path)
    cli.add_argument("-o",type=Path,required=True)
    args = cli.parse_args()
    if args.target=="signum" and not args.primary:
        cli.error("supply --primary from signum/driver.py")
    n = 1 if args.target=="relay" else 2
    a = slot(n,args.primary.read_bytes() if args.primary else release())
    b = slot(n,args.backup.read_bytes()) if args.backup else a
    args.o.write_bytes(pair(a,b))
