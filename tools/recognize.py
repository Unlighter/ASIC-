# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Overlapping pattern compiler for the Relay target.

"""Compile overlapping byte patterns for the released 64-word Relay."""
import argparse
from dataclasses import dataclass
import json
from pathlib import Path
from relay import assemble, image


@dataclass(frozen=True)
class Machine:
    rules: tuple
    states: tuple
    source: str
    # PC-indexed certificates checked against the assembled words by Yosys.
    cuts: tuple


def compile_rules(mapping):
    if not isinstance(mapping, dict) or not mapping:
        raise ValueError("expected {hex pattern: byte}")
    rules = {}
    for key, value in mapping.items():
        if not isinstance(key,str) or type(value) is not int or not 0 <= value <= 255:
            raise ValueError("expected hexadecimal string and byte result")
        pattern = bytes.fromhex(key)
        if not pattern or len(pattern)>15 or pattern in rules:
            raise ValueError("patterns must be distinct and 1..15 bytes long")
        rules[pattern] = value

    prefixes = {p[:i] for p in rules for i in range(len(p))}
    states = tuple(sorted(prefixes,key=lambda p:(len(p),p)))
    ordered = tuple(sorted(rules.items(),key=lambda item:-len(item[0])))
    lines, cuts, actions = [], [], {}

    def emit(text, *certificate):
        lines.append("    "+text)
        cuts.append(certificate)

    for state, prefix in enumerate(states):
        # Only the next characters of live prefixes can advance the machine.
        choices = sorted({p[i] for p in rules for i in range(len(p))
                          if prefix.endswith(p[:i])})
        lines.append(f"s{state}:  # {prefix.hex(' ') or 'idle'}")
        emit("recv r0 a", "receive", state)
        offset = 0
        for j, byte in enumerate(choices):
            window = prefix+bytes([byte])
            target = max(i for i,p in enumerate(states) if window.endswith(p))
            response = next((v for p,v in ordered if window.endswith(p)),None)
            label = f"s{target}"
            if response is not None:
                label = actions.setdefault((response,target),f"event{len(actions)}")
            emit(f"xori r0 {offset^byte}", "dispatch",state,offset,choices[:j],len(choices)-j,0)
            emit(f"jz r0 {label}", "dispatch",state,byte,choices[:j],len(choices)-j,1)
            offset = byte
        emit("jump s0", "dispatch",state,offset,choices,0,0)

    for (value,target),label in actions.items():
        lines.append(label+":")
        emit(f"li r1 {value}", "emit",target,value,0)
        emit("send r1 b", "emit",target,value,1)
        emit(f"jump s{target}", "emit",target,value,2)

    source = "\n".join(lines)+"\n"
    assemble(source)
    return Machine(ordered,states,source,tuple(cuts))


def unique(items):
    if len(dict(items)) != len(items):
        raise ValueError("duplicate key")
    return dict(items)


def load(path):
    return compile_rules(json.loads(path.read_text(),object_pairs_hook=unique))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rules",type=Path)
    parser.add_argument("-o",type=Path)
    parser.add_argument("--prove",action="store_true")
    args = parser.parse_args()
    machine = load(args.rules)
    if args.prove:
        from recognize_proof import prove
        prove(machine)
    if args.o:
        args.o.write_bytes(image(machine.source))
    else:
        print(machine.source,end="")
