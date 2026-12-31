# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Transition table compiler for overlapping symbols.

"""Compile overlapping two-bit patterns into the 64-entry transition table.

The next state is the longest suffix that is also a proper prefix of a
pattern. Hits do not reset the machine, so '111' in '1111' emits twice.
"""
import argparse
import json


def table(emit, reject):
    patterns = list(emit)+list(reject)
    if not patterns or any(not p or set(p)-set("0123") for p in patterns):
        raise ValueError("expected nonempty sequences over symbols 0,1,2,3")
    if any(len(p)>16 for p in patterns):
        raise ValueError("pattern exceeds 16 states")
    states = sorted({p[:n] for p in patterns for n in range(len(p))},key=lambda s:(len(s),s))
    if len(states)>16:
        raise ValueError(f"need {len(states)} states, maximum 16")
    rows = [0]*64
    for i,prefix in enumerate(states):
        for n in range(4):
            seen = prefix+str(n)
            target = max(j for j,s in enumerate(states) if seen.endswith(s))
            rows[i*4+n] = target | (int(seen.endswith(tuple(emit)))<<4) | (int(seen.endswith(tuple(reject)))<<5)
    return rows


def configure(profile):
    """SPI writes with an explicit disable even if the previous input was stuck."""
    yield 0x50,0
    for n,row in enumerate(profile.get("rows",[])):
        yield 128+n,row
    for n,name in enumerate(["limit","offset","pattern","injury"]):
        yield 81+n,profile.get(name,0)
    yield 0x50,profile["mode"]


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--emit", action="append",default=[])
    cli.add_argument("--reject", action="append",default=[])
    args = cli.parse_args()
    print(json.dumps(dict(mode=17,rows=table(args.emit,args.reject))))
