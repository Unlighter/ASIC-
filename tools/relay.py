# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Legacy Relay instruction encoder.

"""Two-pass assembler for the archived Relay register machine."""
import argparse
from pathlib import Path
import re
import struct

BINARY = "mov add sub xor and or".split()
UNARY = "shl shr swap".split()
ALU = BINARY + UNARY + "lt eq rol ror fold reverse not".split()
SOURCES = "probe pins flags ticklo tickhi pads".split()


def unsigned(s, limit, low=0):
    v = int(s, 0)
    if not low <= v <= limit:
        raise ValueError(f"{v} outside {low}..{limit}")
    return v


def reg(s):
    if not re.fullmatch("r[0-7]", s):
        raise ValueError(f"invalid register {s}")
    return int(s[1])


def encode(op, args, targets):
    def dest(label):
        if label not in targets or targets[label] >= 64:
            raise ValueError(f"invalid destination {label}")
        return targets[label]

    if op in ALU:
        unary = op in UNARY or op in ("rol", "ror", "reverse", "not")
        if len(args) != (1 if unary else 2):
            raise ValueError("wrong ALU arity")
        src = 0 if unary else reg(args[1])
        return 0x5000 | reg(args[0]) << 9 | src << 5 | ALU.index(op)
    match op, args:
        case "halt", []:
            return 0
        case "delay", [n]:
            return unsigned(n, 4097, 3) - 2
        case ("li" | "addi" | "xori" | "andi"), [r, k]:
            fn = ["li", "addi", "xori", "andi"].index(op) + 1
            return fn << 12 | reg(r) << 9 | unsigned(k, 255)
        case "read", [r, src]:
            return 0x6000 | reg(r) << 9 | SOURCES.index(src)
        case "out", [r, mask]:
            return 0x7000 | reg(r) << 9 | unsigned(mask, 15)
        case "set", [value, mask]:
            return 0x7100 | unsigned(value, 15) << 4 | unsigned(mask, 15)
        case "jump", [label]:
            return 0x8100 | dest(label)
        case ("jz" | "jnz" | "djnz"), [r, label]:
            fn = ["jz", "jnz", "djnz"].index(op) + 8
            return fn << 12 | reg(r) << 9 | dest(label)
        case "bit", [r, n, label]:
            return 0xb000 | reg(r) << 9 | unsigned(n, 7) << 6 | dest(label)
        case ("recv" | "send"), [r, ("a" | "b") as lane]:
            return (0xc000 if op == "recv" else 0xd000) | reg(r) << 9 | (lane == "b") << 8
        case "wait", [pin, level]:
            return 0xe000 | unsigned(pin, 4) << 9 | unsigned(level, 1) << 8
        case ("msb" | "lsb"), [r, pin]:
            return 0xf000 | reg(r) << 9 | (op == "lsb") << 8 | unsigned(pin, 4)
    raise ValueError(f"unknown instruction or operands for {op}")


def assemble(text):
    labels, lines = {}, []
    for line, raw in enumerate(text.splitlines(), 1):
        code = raw.partition("#")[0].strip().lower()
        if ":" in code:
            label, code = code.split(":", 1)
            if not re.fullmatch("[a-z_][a-z0-9_]*", label) or label in labels:
                raise ValueError(f"line {line}: invalid or duplicate label {label}")
            labels[label] = len(lines)
        if code.strip():
            lines.append((line, *code.split()))
    if not 1 <= len(lines) <= 64:
        raise ValueError(f"expected 1..64 words, got {len(lines)}")
    words = []
    for line, op, *args in lines:
        try:
            words.append(encode(op, args, labels))
        except ValueError as exc:
            raise ValueError(f"line {line}: {exc}") from exc
    return words


def image(source):
    words = assemble(source)
    return struct.pack(">64H", *(words + [0]*(64-len(words))))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("-o", type=Path)
    args = cli.parse_args()
    text = args.source.read_text()
    if args.o:
        args.o.write_bytes(image(text))
    else:
        for index, word in enumerate(assemble(text)):
            print(f"{index:02}  {word:04x}")
