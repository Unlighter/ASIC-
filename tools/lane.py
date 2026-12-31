# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Legacy timed-lane image encoder.

"""Two-lane assembler and image writer. All durations include the issue edge."""
import argparse
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Image:
    od: int
    words: tuple[int, ...]

    def packed(self):
        return bytes([self.od]) + b"".join(w.to_bytes(2, "big") for w in self.words)


def number(s, limit, minimum=0):
    value = int(s, 0)
    if not minimum <= value <= limit:
        raise ValueError(f"{s} outside {minimum}..{limit}")
    return value


def pattern(s):
    if not re.fullmatch("[01z]{4}", s):
        raise ValueError("expected four pin states, P3 first")
    return sum((0 if v == "z" else 16 + int(v)) << i for i, v in enumerate(s[::-1]))


def instruction(name, args, labels):
    def address(label):
        if label not in labels or not 1 <= labels[label] <= 31:
            raise ValueError(f"invalid destination {label}")
        return labels[label]

    def pin(p):
        return number(p, 3) << 10

    def level(v):
        return number(v, 1) << 9

    def hold(v, limit):
        return number(v, limit, 1) - 1

    match name, args:
        case "gate", [kind, states]:
            return {"auto": 0, "tx": 256, "rx": 512, "duplex": 768}[kind] | pattern(states)
        case "drive", [states, t]:
            return 0x1000 | (hold(t, 16) << 8) | pattern(states)
        case "sleep", [t]:
            return 0x2000 | hold(t, 4096)
        case "wait", [p, v, t]:
            return 0x3000 | pin(p) | level(v) | hold(t, 512)
        case "check", [p, v]:
            return 0x4000 | pin(p) | level(v)
        case ("out" | "in"), [p, order, t]:
            return (0x5000 if name == "out" else 0x6000) | pin(p) | (
                {"msb": 0, "lsb": 512}[order]) | hold(t, 512)
        case "count", [n]:
            return 0x7000 | number(n, 255, 1)
        case ("loop" | "jump"), [dest]:
            return (0x8000 if name == "loop" else 0xa000) | address(dest)
        case "if", [p, v, dest]:
            return 0x9000 | pin(p) | level(v) | address(dest)
        case "publish", []:
            return 0xb000
        case ("load" | "xor" | "add" | "and" | "reply" | "fold" | "recall"), [n]:
            fn = ("load", "xor", "add", "and", "reply", "fold", "sample", "recall")
            return 0xc000 | (fn.index(name) << 9) | number(n, 255)
        case "sample", []:
            return 0xcc00
        case "save", []:
            return 0x9100
        case "set", [p, v, t]:
            return 0xc100 | pin(p) | level(v) | hold(t, 256)
        case ("bit" | "ybit"), [i, v, dest]:
            return (0xd100 if name == "ybit" else 0xd000) | (number(i, 7) << 5) | level(v) | address(dest)
        case "width", [p, v, low, high]:
            lo = number(low, 15)
            return 0xe000 | pin(p) | level(v) | (lo << 5) | number(high, 31, lo)
        case "end", []:
            return 0xf000
        case _:
            raise ValueError(f"bad instruction: {name} {' '.join(args)}")


def assemble(source):
    labels, rows = {}, []
    od = 0
    for line, raw in enumerate(source.lower().splitlines(), 1):
        row = raw.partition("#")[0].split()
        if not row:
            continue
        if row[0].endswith(":"):
            key = row.pop(0)[:-1]
            if key in labels or not key.isidentifier():
                raise ValueError(f"line {line}: invalid or duplicate label")
            labels[key] = len(rows)
        if row and row[0] == ".od" and len(row) == 2 and not rows:
            od = number(row[1], 15)
        elif row:
            rows.append((line, row))
    if not 2 <= len(rows) <= 32 or rows[0][1][0] != "gate":
        raise ValueError("expected gate followed by 1..31 instructions")
    if rows[-1][1][0] not in ("end", "publish", "jump"):
        raise ValueError("program could fall off the end")
    words = []
    for line, (op, *args) in rows:
        try:
            if words and op == "gate":
                raise ValueError("gate can only appear at PC 0")
            if op == "publish" and not words[0] & 512:
                raise ValueError("publish without an RX reservation")
            word = instruction(op, args, labels)
            if op in ("if", "bit", "ybit", "loop", "jump") and word & 31 >= len(rows):
                raise ValueError("branch past end")
            words.append(word)
        except (KeyError, ValueError) as exc:
            raise ValueError(f"line {line}: {exc}") from exc
    return Image(od, tuple(words + [0] * (32 - len(words))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("file", type=Path)
    parser.add_argument("-o", "--output", type=Path)
    opts = parser.parse_args()
    image = assemble(opts.file.read_text())
    if opts.output:
        opts.output.write_bytes(image.packed())
    else:
        print(f"open drain {image.od:x}")
        for pc, word in enumerate(image.words):
            print(f"{pc:02}  {word:04x}")
