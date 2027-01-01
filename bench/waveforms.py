# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Waveform illustrations from checked pin samples.

"""Draw pin states from simulated output data and enables after checking trace digests."""
from argparse import ArgumentParser
from pathlib import Path
import json

from rig import OUT, check, fingerprint, resolved

PLOTS = [
    ("i2s", "I²S", 0, 284, ["SD", "SCK", "WS"]),
    ("rgb_led_ws281x", "WS281x", 6380, 7020, ["DIN"]),
    ("qi", "Qi", 1680, 5180, ["DATA"]),
    ("ps2", "PS/2", 0, 2120, ["DATA", "CLK"]),
]


def diagram():
    evidence = json.loads(Path("evidence/trial.json").read_text())
    # Use a shared time origin within each panel. The vertical rules and
    # labels use the same scale as the transition coordinates below.
    rows = ['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="614" viewBox="0 0 1000 614">',
            '<title>Signum RTL pin captures from the four drawn protocols</title>',
            '<desc>Four transmit tests. Each time axis counts launch clocks. '
            'The duration at right applies to the displayed window.</desc>',
            '<rect width="1000" height="614" fill="#0d1117"/>',
            '<g font-family="DejaVu Sans Mono,monospace" font-size="15" fill="#f5f7fa">']
    y = 0
    for name, title, start, end, channels in PLOTS:
        result = evidence[name]
        path = OUT / "replay-rtl" / (name+".trace")
        trace = [int(t, 16) for t in path.read_text().splitlines()]
        check(fingerprint(trace) == result["sha256"] and result["drawn"], name+" source mismatch")
        pins = [resolved(w) for w in trace[1+start:1+end]]
        check(len(pins) == end-start, name+" plot window")
        fields = "  ·  ".join(result["fields"])
        rows += [f'<rect y="{y}" width="1000" height="41" fill="#1b2027"/>',
                 f'<rect y="{y+11}" x="15" width="3" height="19" fill="#ff912f"/>',
                 f'<text x="29" y="{y+26}" font-size="17" font-weight="bold">{title}</text>',
                 f'<text x="131" y="{y+26}">{fields}</text>',
                 f'<text x="980" y="{y+26}" text-anchor="end" fill="#ffc388">'
                 f'{(end-start)*1e6/result["hz"]:.2f} µs</text>']
        y += 57
        for tick in range(5):
            x = 131 + 849*tick/4
            rows.append(f'<path d="M{x:.2f} {y-6}v{len(channels)*34}" stroke="#283138"/>')
        for index, label in enumerate(channels):
            rows += [f'<text x="18" y="{y+15}">{label}</text>',
                     f'<text x="69" y="{y+15}" font-size="14" fill="#b6bec7">UIO{index}</text>']
            previous = None
            commands = []
            for i, byte in enumerate(pins):
                level = byte >> index & 1
                if level != previous:
                    x = 131 + 849*i/len(pins)
                    h = y + 19*(1-level)
                    commands.append(f"H{x:.2f}V{h}" if i else f"M131 {h}")
                    previous = level
            commands.append("H980")
            color = ("#ff922e", "#ffca91", "#ffffff")[index]
            track = "".join(commands)
            rows.append(f'<path d="{track}V{y+19}H131Z" fill="{color}" fill-opacity=".12"/>')
            rows.append(f'<path d="{track}" stroke="{color}" stroke-width="2" fill="none"/>')
            y += 34
        for tick in range(5):
            x = 131 + 849*tick/4
            anchor = ("start" if tick == 0 else "end" if tick == 4 else "middle")
            n = start + (end-start)*tick//4
            rows.append(f'<text x="{x}" y="{y+8}" text-anchor="{anchor}" fill="#b9c2cc" font-size="14">{n}</text>')
        rows.append(f'<text x="20" y="{y+8}" font-size="12" fill="#abb9c6">clock</text>')
        y += 40
    rows.append('</g></svg>')
    return "\n".join(rows)+"\n"


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    file = Path("docs/drawn-pins.svg")
    if cli.parse_args().write:
        file.write_text(diagram())
    else:
        check(file.read_text() == diagram(), "regenerate the capture overview")
