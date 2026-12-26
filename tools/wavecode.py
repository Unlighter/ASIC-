"""Compile a timed, binary line alphabet into a 64-word Relay program."""
import argparse
import json
from pathlib import Path
from relay import assemble


def compile_frame(frame):
    n = frame["bits"]
    idle = frame["idle"]
    hz = frame["hz"]
    if any(type(x) is not int for x in (n, idle, hz)) or not (
            1 <= n <= 56 and 0 <= idle <= 15 and 0 < hz <= 40000000):
        raise ValueError("invalid width, idle level or clock")
    count = (n+7)//8
    code = [f"# {n} bits at {hz} Hz, first byte MSB first, pad last byte on right",
            f"set {idle} 15","frame:"]
    for i in range(count):
        code.append(f"recv r{i} a")
    code.append(f"li r7 {n}")

    def spend(clocks):
        if clocks < 0 or clocks == 1 or clocks > 64*4097:
            raise ValueError(f"unrepresentable timing slack of {clocks} clocks")
        while clocks:
            duration = 4096 if clocks == 4098 else min(4097,clocks)
            code.append("set 0 0" if duration == 2 else f"delay {duration}")
            clocks -= duration

    def emit(pattern, tail):
        for i, (level, clocks) in enumerate(pattern):
            if type(level) is not int or type(clocks) is not int or not 0 <= level < 16:
                raise ValueError("expected an integer level and duration")
            code.append(f"set {level} 15")
            spend(clocks-2-(tail if i+1 == len(pattern) else 0))

    # Each cross-byte carry costs six clocks whichever branch is taken.
    if not frame["zero"] or not frame["one"]:
        raise ValueError("empty symbol")
    emit(frame.get("header",[]), 2)
    code += ["symbol: bit r0 7 high"]
    emit(frame["zero"], 6*count+2)
    code += ["jump shift","high:"]
    emit(frame["one"], 6*count)
    code += ["shift:"]
    for i in range(count):
        code.append(f"shl r{i}")
        if i+1 < count:
            code += [f"bit r{i+1} 7 carry{i}", f"jump after{i}",
                     f"carry{i}: addi r{i} 1", f"after{i}:"]
    code += ["djnz r7 symbol", "set 0 0"]
    emit(frame.get("footer",[]), 0)
    code += [f"set {idle} 15"]
    spend(frame.get("gap",0))
    code.append("jump frame")
    source = "\n".join(code)+"\n"
    assemble(source)
    return source


def library(path=Path("profiles/lines.json")):
    profiles = json.loads(path.read_text())
    return {key: compile_frame(spec) for key,spec in profiles.items()}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("profile", type=Path)
    cli.add_argument("key")
    args = cli.parse_args()
    print(library(args.profile)[args.key], end="")
