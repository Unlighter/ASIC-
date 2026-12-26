"""Use the same operator catalogue as the lane and link campaign."""
from pathlib import Path
import csv
import subprocess
import re
from mutations import candidates

out = Path("build/relay_campaign")
out.mkdir(exist_ok=True)
source = Path("src/relay.v").read_text()
lines = source.splitlines(keepends=True)
rtl, binary = out/"trial.v", out/"trial"
with (out/"results.csv").open("w",newline="") as stream:
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["module","line","column","original","mutant","outcome","first_difference"])
    survivors = []
    # The initializer loop is unrolled in hardware. Reversing its
    # index creates a non-terminating simulation, not a logic change.
    sites = [edit for edit in candidates(source) if "for (" not in lines[edit[0]-1]]
    for row, col, old, new in [(0,0,"",""), *sites]:
        orig = lines[row-1]
        lines[row-1] = orig[:col]+new+orig[col+len(old):]
        rtl.write_text("".join(lines))
        lines[row-1] = orig
        subprocess.run(["iverilog","-g2012","-s","router_tb","-o",binary,
                        "test/router_tb.v",rtl],check=True,timeout=30)
        run = subprocess.run(["vvp",binary],capture_output=True,text=True,timeout=30)
        mismatch = re.search(r"FATAL: test/router_tb.v:\d+: cycle (\d+) got .* want",run.stdout)
        if run.returncode == 0 and "Compared 16363 processor cycles" in run.stdout:
            if not row:
                continue
            survivors.append((row,col))
        elif run.returncode != 1 or not mismatch or not row:
            raise RuntimeError(run.stdout+run.stderr)
        writer.writerow(["relay",row,col+1,old,new,"detected" if mismatch else "survived",
                         mismatch[1] if mismatch else ""])
print(len(sites),"operator edits, survivors",survivors)
if survivors or not sites:
    raise SystemExit(1)
