# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - UART sampling window measurement.

"""Measure the 8N1 receiver aperture through the released chip's pins."""
import json
from pathlib import Path
from itertools import product

from rig import check, compile_chip, replay, upload, fingerprint


PERIODS = range(36, 45)
SKEWS = range(-22, 23)
STRIDE = 560
HZ = 50_000_000


def receiver():
    # The decision travels on the station's spare pin instead of its mailbox.
    frontend = Path("signum/examples/uart.w").read_text().split("send r0")[0]
    return frontend + """xori r0 0x55
jnz r0 bad
drive 1z
jump ready
resync: recover bad
bad: drive 0z
ready: mark 1
delay 120
mark 0
drive zz
jump idle
"""


def frame(period, skew):
    # End the stop bit with the next start. Without that edge, late samples
    # would silently be counted as correct on an idle high bus.
    line = [0] * (period + skew)
    for i in range(8):
        line += [(0x55 >> i) & 1] * period
    line += [1] * period
    line += [0] * (480 - len(line))
    return [1] * 16 + line + [1] * (STRIDE - 496)


def accepts(period, skew):
    # Data bit k starts after a stretched start bit and k ordinary cells.
    # The alternating data, stop and following start have a transition at
    # every boundary. Check the nine half-open sampling windows.
    return all(skew + (k+1)*period <= 60 + 40*k < skew + (k+2)*period
               for k in range(9))


def plan():
    points = list(product(PERIODS, SKEWS))
    batches, pins = [], bytearray()
    for i in range(0, len(points), 4):
        batch = points[i:i+4]
        batches.append(batch)
        lanes = [frame(*x) for x in batch] + [[1]*STRIDE] * (4-len(batch))
        pins.extend(0xaa | sum(b << (2*n) for n, b in enumerate(bits))
                    for bits in zip(*lanes))
    return batches, pins


def measure(work):
    batches, pins = plan()
    code = [receiver()] * 4
    image = upload(code)
    trace = replay(work, image, HZ, pins)
    values = {}
    for i, batch in enumerate(batches):
        window = trace[1+i*STRIDE:1+(i+1)*STRIDE]
        check(all(not w & 0x55 for w in window), "receiver drove an input")
        for lane, point in enumerate(batch):
            pin = 2 << (2*lane)
            strobe = 1 << (17+lane)
            active = [j for j, w in enumerate(window) if w & strobe]
            check(active and active == list(range(active[0], active[-1]+1)),
                  f"missing or repeated decision at {point}")
            check(all(window[j] & pin for j in active), f"floating result at {point}")
            result = {bool(window[j] & (pin << 8)) for j in active}
            check(len(result) == 1, f"unstable decision at {point}")
            values[point] = result.pop()
    errors = [pt for pt in values if values[pt] != accepts(*pt)]
    check(not errors, f"{len(errors)} timing prediction errors, first {errors[:8]}")
    return dict(clock=HZ, periods=list(PERIODS), skew=list(SKEWS),
                rows=["".join("1" if values[p,s] else "0" for s in SKEWS) for p in PERIODS],
                points=len(values), passed=sum(values.values()), clocks=len(trace),
                sha256=fingerprint(trace))


def diagram(data):
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 884 340" width="884" height="340">',
           '<title>UART 8N1 sampling margin at 50 MHz</title>',
           '<rect width="884" height="340" fill="#10151b"/>',
           '<g fill="#ebf2f6" font-family="monospace" font-size="13">',
           '<text x="20" y="27" font-weight="bold">UART RX   /   0x55   /   50 MHz</text>',
           f'<text x="465" y="27" fill="#76e3c5">{data["passed"]} accepted</text>',
           f'<text x="608" y="27" fill="#c1cbd4">{data["points"]-data["passed"]} rejected</text>',
           '<text x="20" y="57">Period</text><text x="110" y="57">Change to start bit length, in clocks</text>',
           '<text x="755" y="57">Pass range</text>']
    for col, s in enumerate(SKEWS):
        if s % 5 == 0:
            svg.append(f'<text x="{117+col*14}" y="81" text-anchor="middle">{s}</text>')
    for row, (p, bits) in enumerate(zip(PERIODS, data["rows"])):
        y = 92+row*23
        svg.append(f'<text x="25" y="{y+14}">{p} clk</text>')
        for col, (s, b) in enumerate(zip(SKEWS, bits)):
            color = "#58cfb0" if b == "1" else "#465565"
            state = "accepted" if b == "1" else "rejected"
            svg.append(f'<rect x="{110+col*14}" y="{y}" width="12" height="20" fill="{color}">'
                       f'<title>Period {p}, skew {s:+d} clocks, {state}</title></rect>')
        bounds = f"{bits.index('1')-22:+d} … {bits.rindex('1')-22:+d}" if "1" in bits else "none"
        svg.append(f'<text x="755" y="{y+14}">{bounds}</text>')
    svg += ['<rect x="417" y="183" width="14" height="22" stroke="white" fill="none" stroke-width="2"/>',
            '<text x="20" y="324">White outline = nominal. One clock = 20 ns. The following start closes the stop window.</text>',
            '</g></svg>']
    return "\n".join(svg)+"\n"


def run(gates, write):
    data = measure(compile_chip(gates))
    files = {"evidence/margin.json": json.dumps(data, indent=2)+"\n",
             "docs/uart-margin.svg": diagram(data)}
    for name, text in files.items():
        if write:
            Path(name).write_text(text)
        else:
            check(Path(name).read_text() == text, f"margin mismatch in {name}")
    print("gates" if gates else "RTL", data["points"], "predictions matched,", data["clocks"],
          "pin samples", data["sha256"])


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--gates", action="store_true")
    mode.add_argument("--write", action="store_true")
    args = parser.parse_args()
    run(args.gates, args.write)
