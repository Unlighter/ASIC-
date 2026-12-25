"""Infer a pulse recognizer from positive and negative width observations.

Observations start at the IF sample, not at the physical edge of a pad.
A matching run includes its first sample. A trailing transition is required.
"""
from pathlib import Path
import argparse
import json

from rivet import assemble


def infer(accept, reject, slack=0, response=16):
    if not accept or not accept[0] or len(accept[0]) > 27:
        raise ValueError("need 1..27 runs")
    if len(accept[0]) % 2 == 0:
        raise ValueError("finish on a falling edge")
    if not isinstance(slack, int) or slack < 0:
        raise ValueError("negative tolerance")
    for trace in accept + reject:
        if len(trace) != len(accept[0]) or any(type(n) is not int or n < 1 for n in trace):
            raise ValueError("all observations must have the same positive integer shape")
    windows = []
    for column in zip(*accept):
        low = max(1, min(column) - slack)
        high = max(column) + slack
        if low > 16 or high > 32:
            raise ValueError("bounds are not encodable without widening")
        windows.append((low, high))
    for trace in reject:
        if all(lo <= n <= hi for n, (lo, hi) in zip(trace, windows)):
            raise ValueError(f"inseparable negative example {trace}")
    lines = ["gate auto zz0z", "if 0 0 idle"]
    for index, (lo, hi) in enumerate(windows):
        lines.append(f"width 0 {1-index%2} {lo-1} {hi-1}")
    lines += [f"set 1 1 {response}", "set 1 0 1", "idle: end"]
    source = "\n".join(lines) + "\n"
    assemble(source)
    return source


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("examples", type=Path)
    args = parser.parse_args()
    print(infer(**json.loads(args.examples.read_text())), end="")
