"""Encode Reach source, retaining Relay's low 16 bits and absolute targets."""
import argparse
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
from host import packet
import relay


def assemble(source):
    labels, lines = {}, []
    for n, raw in enumerate(source.splitlines(), 1):
        line = raw.partition("#")[0].lower().strip()
        if ":" in line:
            label, line = line.split(":", 1)
            if not re.fullmatch(r"[a-z_]\w*", label) or label in labels:
                raise ValueError(f"line {n}: duplicate or invalid label")
            labels[label] = len(lines)
        if line.strip():
            lines.append((n,*line.split()))
    if not 1 <= len(lines) <= 1024:
        raise ValueError("expected 1 to 1024 instructions")
    words = []
    for n, op, *args in lines:
        try:
            if op in ("publish","approve") and len(args)==1:
                word = (1 if op=="publish" else 2)<<26 | relay.reg(args[0])<<9
            elif op=="read" and len(args)==2 and args[1] in ("fieldhi","fieldlo","events"):
                word = 0x6006 + ("fieldhi","fieldlo","events").index(args[1]) + (relay.reg(args[0])<<9)
            elif op in ("jump","jz","jnz","djnz","bit") and args:
                target = labels.get(args[-1],len(lines))
                if target >= len(lines):
                    raise ValueError(f"unloaded destination {args[-1]}")
                word = target<<16 | relay.encode(op,args,{args[-1]:target&63})
            else:
                word = relay.encode(op,args,{})
            words.append(word)
        except ValueError as exc:
            raise ValueError(f"line {n}: {exc}") from exc
    return words


def upload(words, options=0, entry=0):
    if not 0 <= entry < len(words) <= 1024 or not 0 <= options <= 7:
        raise ValueError("bad image length, options or entry point")
    yield 0x44, 0
    yield 0x40, 0
    yield 0x47, options
    for w in words:
        yield 0x41, w&65535
        yield 0x42, w>>16
    yield 0x43, entry


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source",type=Path)
    cli.add_argument("--options",type=int,default=0)
    cli.add_argument("--entry",type=int,default=0)
    cli.add_argument("--binary",type=Path)
    args = cli.parse_args()
    words = assemble(args.source.read_text())
    frames = list(upload(words,args.options,args.entry))
    if args.binary:
        args.binary.write_bytes(struct.pack(f">{len(words)}I",*words))
    for cmd,value in frames:
        print(packet(cmd,value).hex())
