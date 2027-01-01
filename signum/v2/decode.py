# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Protocol decoding of RTL replay traces.

"""Independent decodes of the Icarus captures produced by labtest.py."""
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, "tools")
from frozen import RELEASE_PAYLOAD

work = Path("build/signum")


def capture(n):
    return [int(x,16) for x in (work/f"capture{n}.txt").read_text().splitlines()]


def sigrok(name, raw, hz, decoder, annotations=None):
    path = work/f"{name}.raw"
    path.write_bytes(raw+raw[-1:]*200)
    args = ["sigrok-cli","-i",path,"-I",f"binary:numchannels=8:samplerate={hz}","-P",decoder]
    if annotations:
        args.extend(["-A",annotations])
    r = subprocess.run(args,check=True,capture_output=True,text=True,timeout=20)
    assert "Traceback" not in r.stderr
    (work/f"{name}.txt").write_text(r.stdout)
    return [s.split(": ",1)[-1] for s in r.stdout.splitlines()]


def check_spi():
    pairs = bytes((x>>12)&3 for x in capture(0))
    rows = sigrok("spi",pairs,50000000,"spi:clk=1:mosi=0")
    assert [s for s in rows if len(s)>1]==["5B"],rows
    print("SPI 5B")


def check_usb(i, speed, hz, idle, expect):
    pins = capture(i)
    assert all(x&3 in (0,3) for x in pins)
    raw = bytes((x>>8)&3 if x&3 else idle for x in pins)
    rows = sigrok(speed,raw,hz,"usb_signalling:dp=0:dm=1:signalling="+speed+"-speed,usb_packet")
    assert rows.count(expect)==1 and rows.count("EOP")==1
    if speed=="full":
        assert "CRC16: 0xFF00" in rows and "Stuff bit: 0" in rows
    print(speed,expect)


def check_ethernet():
    wire = capture(1)
    tx = [i for i,w in enumerate(wire) if w & 0x20000]
    assert len(tx)==288 and tx==list(range(tx[0],tx[0]+288))
    assert tx[0]>=296+48
    assert all((wire[i]&3)==3 for i in tx)
    pairs = [(wire[i]>>8)&3 for i in tx]
    packet = bytes(sum(pairs[k+i]<<(i*2) for i in range(4)) for k in range(0,288,4))
    assert packet[:8]==b"\x55"*7+b"\xd5"
    assert packet[8:22]==bytes.fromhex("02000000000202000000000188b5")
    assert packet[22:-4]==RELEASE_PAYLOAD+bytes(41)
    # Verify the serial residue over data plus FCS without the compiler's CRC library.
    crc = 0xffffffff
    for byte in packet[8:]:
        for bit in range(8):
            crc = (crc>>1) ^ (0xedb88320 if (crc^(byte>>bit))&1 else 0)
    assert crc==0xdebb20e3
    assert not any(w&0x20000 for w in capture(2))
    print("RMII TX",len(tx),"pairs, gap",tx[0]-296,"clocks, bad FCS silent")


def check_table():
    stream = "313131000213131320123"
    matches = [i+5 for i in range(len(stream)) if stream[:i+1].endswith("313")]
    assert [i for i,w in enumerate(capture(7)) if w&0x100000]==matches
    assert any(w&0x40000 for w in capture(7))
    print("Overlapping matches",matches,"sticky reject")


if __name__=="__main__":
    check_spi()
    check_usb(3,"full",48000000,1,"DATA0 [ FF ]")
    check_usb(4,"low",24000000,2,"NAK")
    check_ethernet()
    check_table()
