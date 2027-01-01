# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Self-contained browser studio builder.

"""Build a network-independent workbench from the circuit, examples and editor."""
from pathlib import Path
import binascii
import json
import sys

sys.path[:0] = ["signum", "tools"]
from frozen import RELEASE_PAYLOAD
from rmii import responder, reply
from patterns import table
from usb_in import firmware, encode, check

src = Path("signum/v2")
work = Path("build/signum")


def examples():
    ring = [(Path("signum/examples")/(p+".w")).read_text() for p in ["uart","filter","spi","receipt"]]
    uart = "0 ff 00\n40 fe 00\n80 ff 00\n120 fe 00\n400 ff 00"
    yield dict(title="UART → XOR → SPI", hz=50000000, code=ring, stim=uart, cycles=535,
               note="A receives 01. B XORs it with 5A. C clocks out 5B and D returns the checksum to A. Try a new mask in B.")
    loop = "loop: fork 2 loop hit\nhit: addi r0 1\nmark 1\njump loop"
    body = bytes.fromhex("02000000000102000000000288b5")+bytes(range(46))
    frame = b"\x55"*7+b"\xd5"+body+binascii.crc32(body).to_bytes(4,"little")
    pairs = [(b>>k)&3 for b in frame for k in range(0,8,2)]
    lines = [f"{i+8} {x<<6:02x} 80" for i,x in enumerate(pairs) if not i or pairs[i-1]!=x]
    # Keep the payload used to record the archived Ethernet pin traces.
    captured_reply = responder(reply(RELEASE_PAYLOAD))
    for fault in [False,True]:
        yield dict(title="Ethernet · "+("injected error" if fault else "clean FCS"), hz=50000000,
                   code=[captured_reply,loop,"halt",loop], stim="0 00 00\n"+"\n".join(lines)+"\n296 00 00",
                   cycles=680, receiver=dict(mode=47 if fault else 15,limit=288,offset=80,
                                             pattern=0xb588,injury=0x4000+124),
                   note="UI7 qualifies 288 pairs. A transmits a reply on UIO1:0 only after validation. B counts rejects and D counts injected errors. UO1 marks every TX pair.")
    for slow in [False,True]:
        field = 2047
        crc = check([1]*11,5,0x14)
        packet = b"\x69"+(field | (crc<<11)).to_bytes(2,"little")
        width, idle = (16,2) if slow else (4,1)
        rx = [f"0 0{idle} 00"]+[f"{16+i*width} 0{x} 00" for i,x in enumerate(encode(packet,idle))]
        yield dict(title="USB · "+("1.5 Mbit/s NAK" if slow else "12 Mbit/s DATA0"), hz=24000000 if slow else 48000000,
                   code=[firmware(127,15,None if slow else b"\xff",slow)]+["halt"]*3,
                   stim="\n".join(rx),cycles=1080 if slow else 376,
                   note="A checks both wires of a stuffed IN token for address 127, endpoint 15. Change a token bit to suppress the reply.")
    timed = """# Each .at is an absolute bit boundary
# relative to .rate, in symbol periods.
.rate 3000000
.at 0
drive z1
.at 1
drive z0
.at 2
drive z1
.at 3
drive z0
.end 4
drive zz
halt"""
    yield dict(title="Fractional timing",hz=50000000,code=[timed,"halt","halt","halt"],cycles=80,
               stim="0 00 00", note="At 50 MHz each 3 MHz symbol lasts 16 or 17 clocks. Inspect the generated delays. Add instructions to test a missed deadline.")
    yield dict(title="Recover from a timeout",hz=50000000,cycles=120,
               code=[".trap repair\nagain: recv r0 32\ndrive 10\njump again\nrepair: mark 1\nread r2 cause\ndelay 6\nmark 0\nrecover again",
                     "halt","halt","delay 55\nli r1 7\nsend r1 8\nhalt"],
               stim="0 00 00",note="D sends its byte late. A enters its handler, records the cause in r2 and resumes. Change D’s delay to 12.")


    symbols = "313131000213131320123"
    yield dict(title="Overlapping patterns",hz=50000000,cycles=32,
               code=[loop,loop,"halt","halt"],receiver=dict(mode=17,rows=table(["313"],["320"])),
               stim="0 00 00\n"+"".join(f"{i+2} {int(x)<<6:02x} 80\n" for i,x in enumerate(symbols))+f"{len(symbols)+2} 00 00",
               note="Select Markers & events. Pattern 313 emits even when hits overlap. Pattern 320 rejects the frame. B records each rejected frame.")


def reference_code(project, index):
    source = project["code"][:]
    if index==5:
        # Independent 50/3 schedule with nearest-cycle boundaries.
        source[0] = "drive z1\ndelay 16\ndrive z0\ndelay 15\ndrive z1\ndelay 16\ndrive z0\ndelay 16\ndrive zz\nhalt"
    return source


def build():
    sys.path.insert(0, "bench")
    from gallery import presets
    html = (src/"editor.html").read_text()
    app = "\n".join((src/(name+".js")).read_text() for name in ["compiler","sim","editor"])
    html = html.replace("/*APP*/",app).replace("/*NET*/",(work/"model.json").read_text())
    html = html.replace("/*DEMOS*/",json.dumps([*examples(), *(p for p,_ in presets())],ensure_ascii=False))
    (work/"Signum.html").write_text(html)
    print(work/"Signum.html",len(html),"characters")


if __name__=="__main__":
    build()
