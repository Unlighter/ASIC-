"""Compare the UART to SPI path on RTL and the archived routed chip."""
import argparse
from pathlib import Path
import subprocess
from field import Fixture, sources
from recognize import load
from rivet import assemble

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("--gates", action="store_true")
args = cli.parse_args()

fixture = Fixture(0)
for lane,key in enumerate(("uart40_rx","spi0_write")):
    program = assemble(Path("firmware",key+".rv").read_text())
    fixture.spi(128*lane+1)
    for word in program.words:
        fixture.spi(128*lane+2,word)
    fixture.spi(128*lane+3,program.od)
fixture.install(load(Path("examples/recognize/wake.json")).source)
start = len(fixture.ui)
stimulus = bytearray(value for ui in fixture.ui for value in (ui,255))
# Noise, a partial match, overlapping matches of different lengths, then
# another partial match. No SPI host transactions after installation.
for value in bytes.fromhex("ff a5 09 5a a5 5a a5 a5 a5 33 a5 5a"):
    for bit in [0]+[(value>>i)&1 for i in range(8)]+[1]:
        stimulus.extend(bytes([4,254|bit])*347)
stimulus.extend(bytes([4,255])*600)
work = Path("build","recognize-gl" if args.gates else "recognize-rtl")
work.mkdir(parents=True,exist_ok=True)
(work/"stimulus.raw").write_bytes(stimulus)
subprocess.run(["iverilog","-g2012","-s","recognize_tb","-o",work/"sim",
                *sources(work,args.gates),"test/recognize_tb.v"],check=True)
subprocess.run(["vvp","sim"],cwd=work,check=True)
samples = (work/"pins.raw").read_bytes()
assert len(samples)*2 == len(stimulus)
frames, bits = [], None
for a,b in zip(samples[start:],samples[start+1:]):
    assert b >> 4 == 11
    if (a^b)&8:
        if b&8:
            assert bits is not None and len(bits)==8
            frames.append(sum(v<<(7-i) for i,v in enumerate(bits)))
            bits = None
        else:
            assert bits is None
            bits = []
    if not a&2 and b&2:
        assert bits is not None
        bits.append(b&1)
assert bits is None and frames == [34,17,51,51],frames
if args.gates:
    assert samples[25:] == Path("build/recognize-rtl/pins.raw").read_bytes()[25:]
print(len(samples)-25, "qualified clocks and SPI replies",bytes(frames).hex(" "))
