"""Exercise compiled automata and checksums on the frozen release pins."""
import argparse
import json
import re
from pathlib import Path
from random import Random
from struct import unpack
import subprocess
from zipfile import ZipFile

import checkword
from host import packet
from relay import image
from symbols import compile_table, NAMES, pair


def wire(name, data):
    """Independent serial oracle, with the line initially low."""
    result = []
    level = ones = 0
    for b in data:
        if name=="stuff5":
            result.append(b)
            ones = ones+1 if b else 0
            if ones==5:
                result.append(0)
                ones = 0
        elif name=="nrzi":
            level ^= 1-b
            result.append(level)
        elif name=="cmi":
            level ^= b
            result.extend([level,level] if b else [0,1])
        elif name=="manchester":
            result.extend([b,1-b])
        elif name=="differential":
            level ^= b
            result.extend([level^1,level])
        else:
            level ^= 1
            result.append(level)
            level ^= b if name=="mark" else b^1
            result.append(level)
    return result


class Fixture:
    def __init__(self, seed):
        self.rng = Random(seed)
        self.ui = bytearray([4]*32)
        self.checks = []

    def spi(self, op, data=0):
        for byte in packet(op,data):
            for shift in reversed(range(8)):
                bit = byte>>shift&1
                self.ui.extend([bit]*4+[bit|2]*4)
        self.ui.extend([0]*5+[4]*8)

    def install(self, source):
        self.spi(0x30)
        self.spi(0x20)
        for word in unpack(">64H",image(source)):
            self.spi(0x21,word)
        self.spi(0x30,3)
        self.ui.extend([4]*30)

    def stream(self, label, bits, want, crc=False):
        start = len(self.ui)
        for i,b in enumerate(bits):
            pins = 4 | (b<<4) | (32 if crc and i==len(bits)-1 else 0)
            self.ui.extend([pins|8]*self.rng.randint(42,54))
            self.ui.extend([pins]*self.rng.randint(58,70))
        self.checks.append((label,start,len(self.ui),want))

    def build(self):
        for name in NAMES:
            data = [1]*10+[0,0,1,1,0,1]+[self.rng.randrange(2) for _ in range(42)]
            coded = wire(name,data)
            tx,rx = pair(name)
            self.install(compile_table(tx))
            self.stream(name+" send",data,coded)
            self.install(compile_table(rx))
            self.stream(name+" receive",coded,data)
            if name!="nrzi":
                # Construct an invalid symbol in the current line state.
                if name=="stuff5":
                    bad = [0]+[1]*6
                    expected = [0]+[1]*5+["error"]
                else:
                    bad = [1,0] if name=="cmi" else [0,0]
                    if name in ("mark","space"):
                        bad = [coded[-1],0]
                    expected = ["error"]
                self.stream(name+" alarm",bad,expected)
                self.stream(name+" retry",coded,data)
        for name,spec in checkword.PROFILES.items():
            self.install(checkword.program(spec))
            good = spec.bits(b"123456789")
            flip = self.rng.randrange(len(good))
            broken = good.copy()
            broken[flip] ^= 1
            for i,record in enumerate((good,broken,good)):
                self.stream(f"{name} record {i} flip {flip}",record,5 if i==1 else 3,True)

    def verify(self, samples):
        assert len(samples)==len(self.ui)
        for label,a,b,want in self.checks:
            trace = samples[a:b]
            if isinstance(want,int):
                assert trace[-15:]==bytes([want])*15,(label,trace[-1])
                assert not any(trace[64:-100]), label
                continue
            received = []
            previous = samples[a-1]
            for i,v in enumerate(trace):
                if v&1 and not previous&1:
                    assert trace[i:i+16]==bytes([v])*16 and not trace[i+16]&1,label
                    received.append(v>>1&1)
                if v&4 and not previous&4:
                    received.append("error")
                previous = v
            assert received==want,(label,received,want)
        print("Verified",len(self.checks),"pin sequences")


def sources(folder, gates):
    if not gates:
        return sorted(Path("src").glob("*.v"))
    subprocess.run(["python3","tools/verify_archive.py"],check=True)
    with ZipFile("evidence/Rivet-CMOS5L.zip") as archive:
        base = "tt_submission/tt_submission/"
        rev = json.loads(archive.read(base+"pdk.json"))["PDK_VERSION"]
        chip = folder/"chip.v"
        chip.write_bytes(archive.read(base+"tt_um_unlighter_rivet.v"))
    models = []
    for suffix in ("udp","stdcell"):
        part = "sg13cmos5l_"+suffix+".v"
        url = (f"https://raw.githubusercontent.com/IHP-GmbH/IHP-Open-PDK/{rev}/"
               f"ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog/{part}")
        subprocess.run(["curl","-fsSL","--retry","4",url,"-o",folder/part],check=True)
        if suffix=="stdcell":
            # Icarus leaves the delayed arguments of setuphold undriven.
            # Use the direct pin for a functional replay, as in timing/prepare.py.
            cells = (folder/part).read_text()
            cells = re.sub(r"\bspecify\b.*?\bendspecify\b", "", cells, flags=re.S)
            cells = re.sub(r"wire delayed_[^;]+;", "", cells).replace("delayed_", "")
            part = "functional.v"
            (folder/part).write_text(cells)
        models.append(folder/part)
    return ["-DFUNCTIONAL","-DSIM",*models,chip]


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--gates",action="store_true")
    cli.add_argument("--seed",type=int,default=73489)
    args = cli.parse_args()
    work = Path("build","field-gl" if args.gates else "field")
    work.mkdir(exist_ok=True,parents=True)
    f = Fixture(args.seed)
    f.build()
    (work/"stimulus.raw").write_bytes(f.ui)
    (work/"windows.json").write_text(json.dumps(f.checks)+"\n")
    subprocess.run(["iverilog","-g2012","-s","field_tb","-o",work/"sim",
                    *sources(work,args.gates),"test/field_tb.v"],check=True)
    subprocess.run(["vvp","sim"],cwd=work,check=True)
    f.verify((work/"pins.raw").read_bytes())
