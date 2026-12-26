"""Compile a one-bit command dispatch into a stand-alone two-way endpoint.

A rule acts on the request or previous state, then optionally commits
the output as new state. No queue traffic is needed at run time.
"""
import argparse
import json
from pathlib import Path

from rivet import assemble


def byte(number):
    if type(number) is not int or not 0 <= number < 256:
        raise ValueError("expected a byte")
    return number


def operation(rule):
    if not isinstance(rule, dict) or set(rule) - {"from", "mask", "add", "xor", "store"}:
        raise ValueError("unknown operation")
    if rule.get("from") not in ("request", "saved") or type(rule.get("store", False)) is not bool:
        raise ValueError("specify a byte source and boolean store flag")
    lines = ["recall 0"] if rule["from"] == "saved" else []
    mask = byte(rule.get("mask", 255))
    add = byte(rule.get("add", 0))
    xor = byte(rule.get("xor", 0))
    if mask != 255:
        lines.append(f"and {mask}")
    if add:
        lines.append(f"add {add}")
    if xor:
        lines.append(f"xor {xor}")
    if rule.get("store"):
        lines.append("save")
    return lines


def compile_endpoint(spec, transport):
    if not isinstance(spec, dict) or set(spec) != {"bit", "zero", "one"} or byte(spec["bit"]) > 7:
        raise ValueError("choose a command bit and both branches")
    zero, one = (operation(spec[k]) for k in ("zero", "one"))
    # Share a common tail. Every update is one clock. This also bounds
    # the master's required low phase between command and response.
    tail = []
    while zero and one and zero[-1] == one[-1]:
        tail.insert(0, zero.pop())
        one.pop()
    decision = []
    if zero or one:
        decision = [f'ybit {spec["bit"]} 1 high', *zero, "jump merge", "high:", *one, "merge:"]
    body = [*decision, *tail, "reply 0"]
    if transport == "uart":
        prefix = """# 40 MHz, 115200 baud. P0 request, P1 response.
gate auto zz1z
if 0 1 idle
sleep 172
if 0 1 idle
count 8
sleep 345
rx: in 0 lsb 346
loop rx
check 0 1
sleep 174"""
        suffix = """count 8
set 1 0 256
sleep 91
tx: out 1 lsb 346
loop tx
set 1 1 256
sleep 91
idle: end"""
    elif transport == "spi":
        prefix = """# SPI mode 0, 40 MHz. Keep CS low for both bytes.
# P3 CS_n, P2 MISO, P1 SCK, P0 MOSI. Half-period 24..200 clocks.
gate auto zzzz
if 3 1 idle
count 8
rx: wait 1 1 256
check 3 0
in 0 msb 1
wait 1 0 256
loop rx"""
        suffix = """count 8
tx: out 2 msb 1
wait 1 1 256
check 3 0
wait 1 0 256
loop tx
drive zzzz 1
wait 3 1 256
idle: end"""
    else:
        raise ValueError("unknown transport")
    source = "\n".join([prefix, *body, suffix]) + "\n"
    assemble(source)  # refuse overflow instead of truncating the handler
    return source


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("transport", choices=("uart", "spi"))
    args = parser.parse_args()
    print(compile_endpoint(json.loads(args.spec.read_text()), args.transport), end="")
