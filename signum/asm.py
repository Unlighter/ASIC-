# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Station instruction assembler.
#
# Resolve labels in instruction words and check operands before encoding.
# A station accepts at most 256 instructions.

"""Assembler for one Signum station. All labels are word addresses."""
from dataclasses import dataclass
import re

ALU = "mov add sub xor and or shl shr swap lt eq rol ror fold reverse not".split()
OPS = """halt li addi xori andi _ read drive jz jnz djnz bit recv send wait delay
         poly seed load_shift mark edge sample transmit shiftout alarm recover
         fork expect stage handoff msb""".split()
PORTS = "inputs shift cause epc errors pads handling _ crc0 crc1 crc2 crc3".split()


@dataclass(frozen=True)
class Program:
    words: tuple
    entry: int
    vector: int


def number(s, bits):
    n = int(s, 0)
    if not 0 <= n < 1 << bits:
        raise ValueError(f"{s} does not fit {bits} bits")
    return n


def reg(s):
    if not re.fullmatch("r[0-7]", s):
        raise ValueError("expected r0..r7")
    return int(s[1])


def pads(s):
    # Rightmost character drives the lower numbered pin.
    if not re.fullmatch("[01z]{2}", s):
        raise ValueError("expected two pins e.g. z1")
    return sum(((c != "z") * 4 + (c == "1")) << i for i, c in enumerate(s[::-1]))


def attempts(s):
    n = int(s, 0)
    if not 1 <= n <= 4096:
        raise ValueError("duration must be 1..4096")
    return n - 1


def encode(op, args, target):
    if op in ALU:
        a, b = args
        return 5 << 27 | reg(a) << 24 | reg(b) << 21 | ALU.index(op)
    if op == "jump":
        a, = args
        return 8 << 27 | 1 << 20 | target(a) << 8
    if op == "_":
        raise ValueError("reserved opcode")
    base = OPS.index(op) << 27
    if op == "halt":
        if args:
            raise ValueError("halt takes no operands")
        return 0
    if op in ("li", "addi", "xori", "andi", "read", "jz", "jnz", "djnz", "recv", "send", "msb"):
        a, b = args
        base |= reg(a) << 24
        if op == "read":
            if b == "_":
                raise ValueError("reserved port")
            return base | PORTS.index(b)
        if op in ("jz", "jnz", "djnz"):
            return base | target(b) << 8
        if op in ("recv", "send"):
            return base | attempts(b)
        return base | number(b, 3 if op == "msb" else 8)
    if op == "bit":
        a, b, c = args
        return base | reg(a) << 24 | number(b, 3) << 16 | target(c) << 8
    if op in ("wait", "expect"):
        if op == "wait":
            a, b, duration = args
            base |= attempts(duration)
        else:
            a, b = args
        return base | number(a, 3) << 24 | number(b, 1) << 20
    if op in ("edge", "sample", "transmit", "shiftout", "fork"):
        if op == "fork":
            a, left, right = args
        else:
            a, low, high, left, right = args
            base |= pads(low) << 20 | pads(high) << 16
        return base | number(a, 3) << 24 | target(left) << 8 | target(right)
    a, = args
    if op == "drive":
        return base | (reg(a) << 24 | 1 << 20 if a.startswith("r") else pads(a))
    if op in ("delay", "stage", "handoff"):
        return base | attempts(a)
    if op == "load_shift":
        return base | reg(a) << 24
    if op == "recover":
        return base | target(a) << 8
    return base | number(a, 1 if op == "mark" else 8)


def assemble(source):
    labels, directives, rows = {}, {}, []
    try:
        for line, raw in enumerate(source.splitlines(), 1):
            tokens = raw.partition("#")[0].replace(",", " ").split()
            if tokens and tokens[0].endswith(":"):
                name = tokens.pop(0)[:-1]
                if not re.fullmatch("[A-Za-z_]\\w*", name) or name in labels:
                    raise ValueError("bad or duplicate label")
                labels[name] = len(rows)
            if not tokens:
                continue
            op, *args = tokens
            if op in (".entry", ".trap"):
                a, = args
                if op in directives:
                    raise ValueError("duplicate directive")
                directives[op] = a
            elif op in (".poly", ".seed"):
                a, = args
                for byte in number(a, 32).to_bytes(4, "big"):
                    rows.append((line, op[1:], [str(byte)]))
            else:
                rows.append((line, op, args))
        if not 1 <= len(rows) <= 256:
            raise ValueError("expected 1..256 instructions")

        def target(name):
            pc = labels[name] if name in labels else number(name, 8)
            if pc >= len(rows):
                raise ValueError("target outside image")
            return pc

        words = []
        for line, op, args in rows:
            words.append(encode(op, args, target))
        vector = target(directives[".trap"]) if ".trap" in directives else 255
        if ".trap" in directives and vector == 255:
            raise ValueError("255 disables trapping")
        return Program(tuple(words), target(directives.get(".entry", "0")), vector)
    except ValueError as error:
        raise ValueError(f"line {line if source else 1}: {error}") from error
