"""Build a balanced byte dispatcher from 256 user-supplied calibration values."""
import argparse
import json
from pathlib import Path

from assemble import assemble


def program(table):
    if not isinstance(table,list) or len(table)!=256 or any(type(v)!=int or not 0<=v<=255 for v in table):
        raise ValueError("expected 256 output bytes")
    lines = ["# A supplies channel, value and their XOR. Send value + table[channel] on B.",
             "record: recv r0 a", "recv r1 a", "recv r2 a", "xor r2 r0", "xor r2 r1",
             "jnz r2 record"]

    def split(start, bit):
        if bit<0:
            lines.extend([f"addi r1 {table[start]}","jump transmit"])
        else:
            middle = start+(1<<bit)
            lines.append(f"bit r0 {bit} at{middle}")
            split(start,bit-1)
            lines.append(f"at{middle}:")
            split(middle,bit-1)

    split(0,7)
    lines += ["transmit: send r1 b", "jump record"]
    source = "\n".join(lines)+"\n"
    assert len(assemble(source))==775
    return source


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("table",type=Path)
    print(program(json.loads(parser.parse_args().table.read_text())),end="")
