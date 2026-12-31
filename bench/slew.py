# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Transition violations grouped by physical net.

"""Group reported slew violations by routed net in the 65 MHz nominal SPEF."""
from collections import defaultdict
import csv
from hashlib import sha256
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile

from clock65 import ARCHIVE, ROOT, SUBMISSION, corners, project, require


def index_spef(stream):
    """Read OpenROAD's name map and instance connections, ignoring individual RC segments."""
    names, nets, drivers, capacitance = {}, {}, {}, {}
    for line in stream:
        if not line.startswith("*"):
            continue
        if line[1].isdigit():
            ref, name = line.split()
            names[ref] = name.replace("\\", "")
        elif line.startswith("*D_NET "):
            _, ref, cap = line.split()
            net = names[ref]
            capacitance[net] = float(cap)
        elif line.startswith("*I "):
            _, ref, direction, _, cell = line.split()
            instance, port = ref.split(":")
            pin = names[instance]+"/"+port
            require(pin not in nets, "duplicate pin "+pin)
            nets[pin] = net
            if direction == "O":
                require(net not in drivers, "multiple outputs "+net)
                drivers[net] = (pin, cell)
    return nets, drivers, capacitance


def collect():
    require(sha256(ARCHIVE.read_bytes()).hexdigest() == SUBMISSION, "wrong archive")
    with ZipFile(ARCHIVE) as z:
        with z.open("tt_submission/"+project+".nom.spef") as stream:
            nets, drivers, capacitance = index_spef(TextIOWrapper(stream))
        stats = dict(csv.reader(z.read("tt_submission/stats/metrics.csv").decode().splitlines()))
    for corner in corners:
        report = (ROOT/f"nom_{corner}-checks.rpt").read_text()
        groups = defaultdict(list)
        for line in report.splitlines():
            if "(VIOLATED)" in line:
                pin, limit, actual, slack, _ = line.split()
                groups[nets[pin]].append((pin, limit, actual, slack))
        count = sum(map(len, groups.values()))
        require(count == int(stats["design__max_slew_violation__count__corner:nom_"+corner]),
                "incomplete pin list "+corner)
        print(corner, count, "pins on", len(groups), "nets")
        # The report is already sorted by worst slack first.
        for net, rows in groups.items():
            driver, cell = drivers[net]
            for row in rows:
                yield (corner, net, driver, cell, capacitance[net], *row)


if __name__ == "__main__":
    path = Path("build/bench/slew.csv")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["corner", "net", "driver", "cell", "spef_pf", "pin",
                         "limit_ns", "slew_ns", "slack_ns"])
        writer.writerows(collect())
    print(path)
