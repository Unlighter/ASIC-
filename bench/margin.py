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
    """One square per tested period and skew. Color encodes a binary decision."""
    passed, rejected = "#f58220", "#ffffff"
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 388" width="1000" height="388">',
           '<title>UART 8N1 sampling margin at 50 MHz</title>',
           '<desc>Orange squares are accepted frames. White squares are rejected. '
           'A black dot marks the nominal 40-clock period with no skew.</desc>',
           '<rect width="1000" height="388" fill="#0d1117"/>',
           '<rect width="1000" height="51" fill="#1b2027"/>',
           '<g fill="#ffffff" font-family="DejaVu Sans Mono,monospace" font-size="15">',
           '<text x="20" y="32" font-size="18" font-weight="bold">UART RX  /  0x55  /  50 MHz</text>',
           f'<rect x="604" y="18" width="15" height="15" fill="{passed}"/>',
           f'<text x="630" y="31">{data["passed"]} accepted</text>',
           f'<rect x="804" y="18" width="15" height="15" fill="{rejected}"/>',
           f'<text x="830" y="31">{data["points"]-data["passed"]} rejected</text>',
           '<text x="20" y="80">Period</text>',
           '<text x="108" y="80">Change in start bit length (clocks)</text>',
           '<text x="852" y="80">Pass range</text>']
    for col, skew in enumerate(SKEWS):
        if skew % 5 == 0:
            svg.append(f'<text x="{115+col*16}" y="105" fill="#c2cad2" text-anchor="middle">{skew}</text>')
    for row, (period, bits) in enumerate(zip(PERIODS, data["rows"])):
        y = 116+row*25
        svg.append(f'<text x="20" y="{y+16}">{period} clk</text>')
        for col, (skew, bit) in enumerate(zip(SKEWS, bits)):
            x = 108+col*16
            color = passed if bit == "1" else rejected
            state = "accepted" if bit == "1" else "rejected"
            svg.append(f'<rect x="{x}" y="{y}" width="14" height="22" fill="{color}">'
                       f'<title>Period {period}, skew {skew:+d} clocks, {state}</title></rect>')
            if period == 40 and skew == 0:
                svg.append(f'<circle cx="{x+7}" cy="{y+11}" r="4.5" fill="#0d1117"/>')
        bounds = f"{SKEWS[bits.index('1')]:+d} … {SKEWS[bits.rindex('1')]:+d}" if "1" in bits else "none"
        svg.append(f'<text x="852" y="{y+16}">{bounds}</text>')
    svg += ['<text x="20" y="370" fill="#ccd3da">Black dot = nominal. One clock = 20 ns. The following start closes the stop window.</text>',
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
