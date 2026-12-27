"""Sweep host bit rate and sampling phase on the two USB receivers."""
from collections import defaultdict
import csv
from pathlib import Path
import subprocess

from test import nrzi, data_packet


def sweep(full, report):
    profile, nominal = ("full",4) if full else ("low",16)
    work = Path("build",profile)
    work.mkdir(parents=True,exist_ok=True)
    arguments = ["-DFAST","build/reach/usb.v"] if full else ["src/usb.v"]
    subprocess.run(["iverilog","-g2012","-s","rate_tb","-o",work/"sim",
                    *arguments,"test/rate_tb.v"],check=True)
    index = defaultdict(list)
    vectors = [bytes([b])*8 for b in (0,255,0xaa,0x7e,0xf8)] + [bytes(range(8))]
    with (work/"bus.raw").open("wb") as f:
        trial = 0
        for error in range(-10,11):
            for phase in range(8):
                for vector in vectors:
                    packet = data_packet(vector,False)
                    for bad in (0,1):
                        f.write(bytes([13,5,5,1,1,1]))
                        payload = packet[:-1] + bytes([packet[-1]^bad])
                        levels = nrzi(payload)[::16]
                        # Accumulate phase without rounding individual bits.
                        den = 8*(100+error)
                        acc = phase*(100+error)
                        for symbol in levels:
                            duration,acc = divmod(acc+8*100*nominal,den)
                            f.write(bytes([symbol])*duration)
                        f.write(bytes([1])*(nominal*4))
                        index[error].append((trial,bad,(0xc3,8,int.from_bytes(vector,"little"))))
                        trial += 1
    subprocess.run(["vvp","sim"],cwd=work,check=True)
    seen = defaultdict(list)
    for row in (work/"packets.txt").read_text().splitlines():
        i,*fields = row.split()
        seen[int(i)].append(tuple(int(s,16) for s in fields))
    clean = []
    for error,records in index.items():
        ok = wrong = damaged = 0
        for i,bad,expected in records:
            got = seen[i]
            if bad:
                damaged += bool(got)
            elif got==[expected]:
                ok += 1
            elif got:
                wrong += 1
        report.writerow([profile,error,ok,48-ok-wrong,wrong,damaged])
        if ok==48 and not wrong and not damaged:
            clean.append(error)
        if error==0:
            assert ok==48 and not wrong and not damaged
    print(profile,"error-free grid points",clean)


with Path("build/rates.csv").open("w") as out:
    w = csv.writer(out,lineterminator="\n")
    w.writerow(["mode","rate_error_percent","accepted","missed","incorrect","bad_crc_accepted"])
    sweep(False,w)
    sweep(True,w)
