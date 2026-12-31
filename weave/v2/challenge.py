# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Differential tests for generated symbol detectors.

"""Compile new detector pairs and check them against a direct suffix oracle.

Run on a frozen receiver and table compiler. The default seed is derived
from the compiler commit. Supply any 64-bit seed to try different cases.
"""
import argparse
from collections import Counter
import random
import subprocess
from pathlib import Path

from patterns import configure, table
from pipeline import image

work = Path("build/weave2")
pulse = "idle: fork 2 idle hit\nhit: mark 1\nmark 0\njump idle"


def challenge(seed, count):
    rng = random.Random(seed)
    totals = Counter()

    def sequence(size):
        return "".join(str(rng.randrange(4)) for _ in range(size))

    for i in range(count):
        emit = [sequence(5),sequence(4)]
        reject = [sequence(5),sequence(4)]
        rows = table(emit,reject)
        from host import packet
        config = b"".join(packet(*x) for x in configure(dict(mode=17,rows=rows)))
        stream = config+image([pulse,pulse,"halt","halt"])
        (work/"image.txt").write_text(stream.hex("\n",4)+"\n")
        trace = [4<<8]*10
        want = Counter()
        for n in range(32):
            text = sequence(31)+(emit+reject+[""])[n%5]+sequence(18+n)
            # No automaton in the reference. Each clock looks at the
            # literal suffix, restarting at the frame delimiter.
            for j,symbol in enumerate(text):
                if text[:j+1].endswith(tuple(emit)):
                    want[len(trace)+3] |= 16
                    totals["emit"] += 1
                trace.append((132<<8)|(int(symbol)<<6))
            fail = any(p in text for p in reject)
            want[len(trace)+5] |= 4 if fail else 2
            totals["fail" if fail else "pass"] += 1
            trace += [4<<8]*12
        (work/"stim.txt").write_text("00\n"+"".join(f"{s:04x}\n" for s in trace))
        p = subprocess.run(["vvp","lab-replay"],cwd=work,check=True,text=True,capture_output=True)
        observed = [int(s,16) for s in p.stdout.splitlines() if len(s)==6]
        assert len(observed)==len(trace)+1
        for tick,w in enumerate(observed):
            assert (w&255)==0 and (w>>16)&22==want[tick], (i,tick,w,want[tick])
        totals["tables"] += 1
        totals["clocks"] += len(observed)
    return dict(totals)


if __name__=="__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--seed",type=lambda n:int(n,0),default=0xcef8a60bcf53bd7f)
    args.add_argument("--count",type=int,default=12)
    options = args.parse_args()
    if options.count<1 or not 0<=options.seed<2**64:
        args.error("expected a positive case count and a 64-bit seed")
    print(hex(options.seed),challenge(options.seed, options.count))
