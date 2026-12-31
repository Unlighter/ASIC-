# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Protocol replay on the released design.

"""Replay the public draw and the six extra formats on the frozen chip."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from draw import draw, POOL
from formats import FORMATS
from observe import annotations, observe
from rig import OUT, assemble, check, compile_chip, fingerprint, replay, resolved, upload
import decode

RESULT = Path("evidence/trial.json")
NAMES = dict(ps2="PS/2", rgb_led_ws281x="WS281x", i2s="I²S", qi="Qi",
             ir_nec="NEC IR", ir_rc5="RC-5", dali="DALI", dmx512="DMX512",
             cec="HDMI-CEC", mdio="MDIO")


def experiment():
    beacon = json.loads(Path("evidence/round.json").read_text())
    selected = draw(beacon)
    check(set(FORMATS) == set(POOL) == set(NAMES), "candidate list changed")
    for name in [*selected, *(p for p in POOL if p not in selected)]:
        key = bytes.fromhex(beacon["randomness"]) + name.encode("ascii")
        data = sha256(key).digest()[8:11]
        chosen = name in selected
        if chosen:
            check(selected[name] == data.hex(), "payload mismatch")
        case = FORMATS[name](*data)
        sources = case.sources()
        code = sources + ["halt"] * (4-len(sources))
        project = dict(title=("Draw · " if chosen else "Extra · ") + NAMES[name],
                       code=code, cycles=len(case.levels)+2, hz=case.hz,
                       stim="0 ff 00", note=case.note)
        yield name, chosen, data, case, project


def check_pads(case, trace):
    check(len(trace) == len(case.levels)+3 and trace[0] == 0x200000,
          "bad launch")
    check(trace[-2:] == [0, 0], "stations failed to stop and release")
    for index, (vector, word) in enumerate(zip(case.levels, trace[1:])):
        value = int(vector.replace("z", "0"), 2)
        enables = int("".join("0" if x == "z" else "1" for x in vector), 2)
        check(word == (0x200000 | value << 8 | enables), f"drive or enable at cycle {index+1}")
        check(not (value & case.pullup), "open-drain high")


def run(work, name, chosen, data, case, project):
    code = project["code"]
    image = upload(code)
    trace = replay(work, image, case.hz, b"\xff"*project["cycles"])
    check_pads(case, trace)
    pins = trace[1:-2]
    expected = observe(name, data, pins)
    # Exercise the protocol decoder independently of the waveform equality test.
    wrong = bytes([data[0] ^ 1, data[1], data[2]])
    try:
        observe(name, wrong, pins)
    except ValueError:
        pass
    else:
        raise ValueError(f"{name} accepted a wrong payload")
    raw = bytes(map(resolved, pins))
    decode.work = work
    lines = decode.sigrok(name, raw, case.hz, case.decoder)
    annotations(lines, expected)
    (work / (name+".bin")).write_bytes(image)
    (work / (name+".json")).write_text(json.dumps(project, ensure_ascii=False, indent=2)+"\n")
    (work / (name+".trace")).write_text("".join(f"{word:06x}\n" for word in trace))
    result = dict(drawn=chosen, payload=data.hex(), hz=case.hz, samples=len(trace),
                  words=[len(assemble(s).words) for s in code], decoder=case.decoder,
                  fields=expected, sha256=fingerprint(trace))
    print(name, result["samples"], result["fields"], result["sha256"][:16], flush=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--gates", action="store_true")
    mode.add_argument("--write", action="store_true")
    parser.add_argument("--only", nargs="+", choices=POOL)
    args = parser.parse_args()
    if args.only and args.write:
        parser.error("only a complete RTL run can regenerate the evidence")
    work = compile_chip(args.gates)
    results = {}
    for row in experiment():
        if not args.only or row[0] in args.only:
            results[row[0]] = run(work, *row)
    if args.write:
        RESULT.write_text(json.dumps(results, indent=2)+"\n")
    else:
        recorded = json.loads(RESULT.read_text())
        check(set(recorded) == set(POOL), "incomplete evidence")
        for name, result in results.items():
            check(recorded[name] == result, f"{name} differs from the recorded RTL")
