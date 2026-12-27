"""Boot both top levels through SPI. Test fallback and no-write failures."""
from pathlib import Path
import subprocess
from slots import release, slot, seal, pair
from asm import assemble
from driver import load
from host import packet

assert seal(b"123456789")[-4:]==bytes.fromhex("0376e6e7")
out = Path("build/boot")
out.mkdir(parents=True,exist_ok=True)
subprocess.run(["python3","weave/build.py"],check=True)
for target in [1,2]:
    folder = Path("src" if target==1 else "build/weave")
    flags = [] if target==1 else ["-DWEAVE"]
    subprocess.run(["iverilog","-g2012","-s","boot_tb","-o",out/"sim",*flags,
                    "boot/loader.v","boot/check_tb.v",*folder.glob("[a-z]*.v")],check=True)
    if target==1:
        data = release()
    else:
        prog = assemble("mark 1\ndrive z1\nloop: jump loop")
        data = b"".join(packet(op,v) for op,v in load(0,prog))+packet(0x40,1)
    good = slot(target,data)
    corrupt = good[:-1]+bytes([good[-1]^1])
    bad_inner = bytearray(good[:-4])
    bad_inner[11] ^= 1
    cases = [(good,corrupt,0),(corrupt,good,1),(corrupt,corrupt,2),
             (slot(3-target,data),seal(bad_inner),2),
             (good[:4]+bytes(4),good[:4]+bytes.fromhex("00001001"),2)]
    if target==2:
        full = slot(2,packet(0x43,0)*(4096-len(data)//4)+data)
        cases.append((full,corrupt,0))
    for a,b,want in cases:
        (out/"rom.bin").write_bytes(pair(a,b))
        subprocess.run(["vvp","sim",f"+want={want}"],cwd=out,check=True,timeout=120)
