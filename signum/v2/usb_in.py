# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - USB IN transaction program generator.

"""Compile a USB IN transaction into one 256-word instruction memory.

D+ is bit zero and D- bit one. Start from J. The matcher compares both
wires of the complete precomputed token including stuffing and CRC5.
"""
from asm import assemble


def bits(data):
    for byte in data:
        for i in range(8):
            yield (byte>>i)&1


def check(stream, width, poly):
    mask = (1<<width)-1
    remainder = mask
    for bit in stream:
        remainder = (remainder>>1) ^ (poly if (remainder^bit)&1 else 0)
    return mask^remainder


def encode(data, idle):
    # The last bit of SYNC starts the ones run.
    line = idle
    ones = 0
    for bit in bits(b"\x80"+data):
        if not bit:
            line ^= 3
            ones = 0
        else:
            ones += 1
        yield line
        if ones==6:
            ones = 0
            line ^= 3
            yield line
    yield from (0,0,idle)


def firmware(address, endpoint, data=None, slow=False):
    if address not in range(128) or endpoint not in range(16):
        raise ValueError("address 0..127 and endpoint 0..15 required")
    field = address | (endpoint<<7)
    crc5 = check(((field>>i)&1 for i in range(11)),5,0x14)
    token = b"\x69"+(field | (crc5<<11)).to_bytes(2,"little")
    if data is None:
        reply = b"\x5a"
    else:
        crc16 = check(bits(data),16,0xa001)
        reply = b"\xc3"+data+crc16.to_bytes(2,"little")
    clocks, idle = (16,2) if slow else (4,1)
    rows = [".trap skip",f"idle: wait 0 {idle&1} 4096"]
    for index,line in enumerate(encode(token,idle)):
        rows.append(f"wait 0 {line&1} 4096" if not index else f"expect 0 {line&1}")
        rows.extend((f"expect 1 {line>>1}", f"delay {clocks-2}"))
    rows.append(f"delay {2*clocks}")
    for line in encode(reply,idle):
        rows.extend((f"drive {line:02b}", f"delay {clocks-1}"))
    rows.extend(("drive zz", "jump idle", f"skip: delay {36*clocks}", "recover idle"))
    source = "\n".join(rows)+"\n"
    assemble(source)  # Reject overfull images, including stuffing.
    return source


if __name__=="__main__":
    import argparse
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("address", type=int)
    cli.add_argument("endpoint", type=int)
    cli.add_argument("--low-speed", action="store_true")
    cli.add_argument("--data", type=bytes.fromhex, help="hex DATA0 payload, defaults to NAK")
    args = cli.parse_args()
    print(firmware(args.address,args.endpoint,args.data,args.low_speed), end="")
