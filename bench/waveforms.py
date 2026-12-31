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
    rows = ['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="494" viewBox="0 0 1000 494">',
            '<title>Signum RTL pin captures from the four drawn protocols</title>',
            '<rect width="1000" height="494" fill="#10151b"/>',
            '<g font-family="monospace" font-size="14" fill="#f2f6fa">']
    y = 29
    for name, title, start, end, channels in PLOTS:
        result = evidence[name]
        path = OUT / "replay-rtl" / (name+".trace")
        trace = [int(t, 16) for t in path.read_text().splitlines()]
        check(fingerprint(trace) == result["sha256"] and result["drawn"], name+" source mismatch")
        pins = [resolved(w) for w in trace[1+start:1+end]]
        check(len(pins) == end-start, name+" plot window")
        fields = "  ·  ".join(result["fields"])
        rows += [f'<text x="20" y="{y}" font-size="16" font-weight="bold">{title}</text>',
                 f'<text x="131" y="{y}">{fields}</text>',
                 f'<text x="980" y="{y}" text-anchor="end" fill="#bcc9d5">{(end-start)*1e6/result["hz"]:.2f} µs</text>']
        y += 14
        for index, label in enumerate(channels):
            rows += [f'<text x="20" y="{y+15}">{label}</text>',
                     f'<text x="74" y="{y+15}" fill="#adb9c9">UIO{index}</text>']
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
            color = ("#76e3c5", "#fdcd73", "#90bafb")[index]
            rows.append(f'<path d="{"".join(commands)}" stroke="{color}" stroke-width="1.7" fill="none"/>')
            y += 32
        for tick in range(5):
            x = 131 + 849*tick/4
            anchor = ("start" if tick == 0 else "end" if tick == 4 else "middle")
            n = start + (end-start)*tick//4
            rows.append(f'<text x="{x}" y="{y+8}" text-anchor="{anchor}" fill="#abb9c6" font-size="12">{n}</text>')
        rows.append(f'<text x="20" y="{y+8}" font-size="12" fill="#abb9c6">clock</text>')
        y += 50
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
