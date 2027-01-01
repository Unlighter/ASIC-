# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Switching activity and routing energy estimates.

"""Measure a limited component of routing energy and check Tiny Tapeout's power reports."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from io import TextIOWrapper
import json
from pathlib import Path
from zipfile import ZipFile

from rig import BASE, OUT, check, compile_chip, replay, upload
from frozen import RELEASE_TOP


REPORTS = Path("evidence/power")
CELLS = 800  # Two consecutive ten-bit UART characters at 40 clocks per bit.
VOLTAGE = 1.2
LOG_SHA = "ef36aadf3bbfd4b791abe242c0c7a3df6f211b170ae1717181ae7337f21e758e"
CORNERS = ("fast_1p32V_m40C", "typ_1p20V_25C", "slow_1p08V_125C")


def extract(log):
    h = sha256()
    with open(log, "rb") as f:
        for chunk in iter(lambda: f.read(1<<20), b""):
            h.update(chunk)
    check(h.hexdigest() == LOG_SHA, "expected the GDS_logs artifact for run 52585947932")
    with ZipFile(log) as archive, ZipFile(BASE) as chip:
        root = "runs/wokwi/"
        check(archive.read(root+"final/metrics.csv") == chip.read("tt_submission/stats/metrics.csv"),
              "metrics differ from release")
        for name in CORNERS:
            key = f"{root}58-openroad-stapostpnr/nom_{name}/power.rpt"
            (REPORTS / (name + ".rpt")).write_bytes(archive.read(key))


def capacitors():
    # In the extracted SPEF, a three-column CAP row is capacitance to
    # ground. Four columns describe coupling to a second node, excluded here.
    caps, names = {}, {}
    with ZipFile(BASE) as chip:
        path = f"tt_submission/{RELEASE_TOP}.nom.spef"
        source = TextIOWrapper(chip.open(path), encoding="ascii")
        section = ""
        units = None
        for line in source:
            if line.startswith("*C_UNIT "):
                units = line.split()[1:]
            if line.startswith("*D_NET "):
                key = line.split()[1]
                current = names.get(key, key)
                check(current not in caps, "duplicate net")
                caps[current] = 0.0
                section = ""
            elif line.startswith(("*NAME_MAP", "*CAP", "*RES", "*PORTS", "*END")):
                section = line.strip()
            elif section == "*NAME_MAP" and line.startswith("*"):
                index, name = line.split()
                names[index] = name
            elif section == "*CAP":
                fields = line.split()
                if len(fields) == 3:
                    caps[current] += float(fields[2])
        check(units == ["1", "PF"], "unexpected capacitance scale")
    return caps


def activity(vcd, caps):
    by_id = defaultdict(list)
    state, edges, unknown = {}, Counter(), set()
    start = end = None
    with vcd.open() as f:
        for line in f:
            if line.startswith("$var "):
                _, _, width, symbol, name, *_ = line.split()
                name = name.lstrip("\\")
                if width == "1" and name in caps:
                    by_id[symbol].append(name)
            if line.startswith("#"):
                end = int(line[1:])
                if start is None:
                    start = end
            if line[0] not in "01xz":
                continue
            symbol = line[1:].strip()
            if symbol in by_id:
                if line[0] in "xz":
                    unknown.add(symbol)
                if line[0] == "1" and state.get(symbol) == "0":
                    edges[symbol] += 1
                state[symbol] = line[0]
    observed = {name: edges[symbol] for symbol in state if symbol not in unknown
                for name in by_id[symbol]}
    check(end-start == CELLS*20_000, "unexpected VCD time range")
    check(observed.get("clk") == CELLS, "missing clock cycles")
    check(len(observed) > len(caps)*0.90, "insufficient SPEF annotation")
    energy = sum(caps[name]*VOLTAGE**2*n for name,n in observed.items())
    return dict(spef_nets=len(caps), observed=len(observed), rises=sum(observed.values()),
                energy_pj=round(energy, 3), pj_per_clock=round(energy/CELLS, 4))


def sample():
    # Use the same model and host interface, opening the VCD only after
    # boot. The SPI programming interval contributes no transitions.
    OUT.mkdir(parents=True, exist_ok=True)
    fixture = OUT/"power.v"
    text = Path("signum/v2/replay.v").read_text()
    key = '        $display("%02h%02h%02h",uo,drive,oe);'
    check(key in text, "missing launch observation")
    text = text.replace(key, '''        repeat(64) tick;
        $dumpfile("nets.vcd");
        $dumpvars(1,dut);
''' + key, 1)
    fixture.write_text(text)
    work = compile_chip(True, fixture)
    caps = capacitors()
    # Start bit, eight LSB-first bits of 0x55 and stop. Two instructions
    # suffice per bit. No activity after the two complete characters.
    tx = "delay 64\n" + "drive z0\ndelay 39\ndrive z1\ndelay 39\n"*10 + "halt"
    rows = {}
    for lanes in [0, 1, 4]:
        code = [tx]*lanes + ["halt"]*(4-lanes)
        trace = replay(work, upload(code), 50_000_000, b"\xff"*CELLS)
        mask = sum(1 << 2*i for i in range(lanes))
        for k, w in enumerate(trace[1:]):
            check((w & 0xffff) == (mask | (mask*(k//40 % 2) << 8)), f"TX timing {lanes} {k}")
        rows[str(lanes)] = activity(work/"nets.vcd", caps)
        print(lanes, rows[str(lanes)], flush=True)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--logs", help="original Tiny Tapeout GDS_logs.zip")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    REPORTS.mkdir(exist_ok=True, parents=True)
    if args.logs:
        extract(args.logs)
    result = sample()
    path = REPORTS/"activity.json"
    if args.write:
        path.write_text(json.dumps(result, indent=2)+"\n")
    else:
        check(result == json.loads(path.read_text()), "activity regression")
