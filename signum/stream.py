# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - One-symbol-per-clock state machine compiler.

"""Lower a binary state machine to a one-clock-per-symbol Signum image.

Input is the dedicated probe, sampled on every first symbol. Each row has
two arcs (next state, output). '' releases the pair, '!' pulses the high pin.
A two-symbol arc occupies two clocks. No implicit instruction between rows.
"""
from asm import assemble, pads
from symbols import validate


def compile_table(table, polynomial=0x04c11db7, seed=0xffffffff):
    validate(table)
    # UI7 is the common synchronous trigger. The marker precedes the first
    # symbol by one clock, so a test peer can align without inspecting the PC.
    source = [f".poly {polynomial}", f".seed {seed}",
              "arm: fork 3 arm begin", "begin: mark 1"]
    tails = {}
    for i,row in enumerate(table):
        actions, targets = [], []
        for dest, text in row:
            out = {"": "zz", "!": "10"}.get(text, "0"+text[:1])
            actions.append(out)
            target = f"s{dest}"
            if len(text) == 2:
                target = tails.setdefault((dest,text[1]),f"tail{len(tails)}")
            targets.append(target)
        source.append(f"s{i}: sample 2 " + " ".join(actions+targets))
    for (dest,bit),name in tails.items():
        source.append(f"{name}: edge 2 0{bit} 0{bit} s{dest} s{dest}")
    program = assemble("\n".join(source))
    check(table, program.words)
    return program


def check(table, words):
    """Decode both paths of each emitted row. Check timing as well as values."""
    validate(table)
    if not 10+len(table) <= len(words) <= 256:
        raise ValueError("invalid image size")
    for i,row in enumerate(table):
        for bit,(dest,text) in enumerate(row):
            word = words[10+i]
            if word >> 24 != (21 << 3 | 2):
                raise ValueError("wrong sampling instruction")
            action = (word >> (16 if bit else 20)) & 15
            next_pc = (word >> (0 if bit else 8)) & 255
            want = {"": "zz", "!": "10"}.get(text, "0"+text[:1])
            if action != pads(want):
                raise ValueError("wrong first symbol")
            if len(text) == 2:
                if next_pc >= len(words):
                    raise ValueError("missing second symbol")
                tail = words[next_pc]
                for choice in (0,1):
                    act = (tail >> (16 if choice else 20)) & 15
                    pc = (tail >> (0 if choice else 8)) & 255
                    if tail >> 24 != (20 << 3 | 2) or act != pads("0"+text[1]) or pc != dest+10:
                        raise ValueError("wrong second symbol or destination")
            elif next_pc != dest+10:
                raise ValueError("wrong destination")
