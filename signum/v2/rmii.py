# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Ethernet response program generator.

"""Compile a fixed Ethernet II reply for an aligned two-bit PHY interface.

The wire receiver on D filters the input and pulses station A. Mark 1
on UO1 brackets every TX pair on UIO1:0, including the preamble and FCS.
"""
import argparse
import binascii
from itertools import groupby

from asm import assemble


def ethernet(destination, source, kind, payload):
    if len(destination)!=6 or len(source)!=6 or not 0x600<=kind<=0xffff or len(payload)>1500:
        raise ValueError("expected two MAC addresses, an EtherType and at most 1500 bytes")
    body = destination+source+kind.to_bytes(2,"big")+payload.ljust(46,b"\0")
    return b"\x55"*7+b"\xd5"+body+binascii.crc32(body).to_bytes(4,"little")


def symbols(frame):
    return [(byte>>i)&3 for byte in frame for i in (0,2,4,6)]


def responder(frame, gap=52):
    if not 48<=gap<=4096 or not frame.startswith(b"\x55"*7+b"\xd5"):
        raise ValueError("expected at least 48 idle clocks and a preamble")
    runs = [(k,len(list(g))) for k,g in groupby(symbols(frame))]
    assert runs[0]==(1,31)
    lines = ["# UO1 is TX_EN, UIO1:0 are TXD1:0",
             "drive 01","listen: fork 2 listen transmit_now",
             f"transmit_now: delay {gap}","mark 1","delay 30"]
    for symbol,n in runs[1:]:
        lines.append(f"drive {symbol:02b}")
        n -= 1
        while n:
            lines.append(f"delay {min(4096,n)}")
            n -= min(4096,n)
    lines.extend(("mark 0","jump 0"))
    source = "\n".join(lines)+"\n"
    if len(assemble(source).words)>256:
        raise ValueError("reply exceeds instruction store")
    return source


DEFAULT_PAYLOAD = b"SIGNUM"


def reply(payload=DEFAULT_PAYLOAD):
    return ethernet(bytes.fromhex("020000000002"),bytes.fromhex("020000000001"),0x88b5,payload)


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--payload",type=bytes.fromhex,default=DEFAULT_PAYLOAD)
    cli.add_argument("--gap",type=int,default=52)
    args = cli.parse_args()
    print(responder(reply(args.payload),args.gap),end="")
