"""Compile structured Reach programs and bounded Ethernet reply policies."""
import argparse
import ast
from pathlib import Path
import sys

from assemble import assemble
from structured import Compiler


class WideCompiler(Compiler):
    sources = [*Compiler.sources, "events", "fieldlo", "fieldhi"]
    actions = ("publish", "approve")


POLL = """poll: read r0 events
andi r0 1
jz r0 poll
"""
DRAIN = """drain: read r0 events
andi r0 1
jnz r0 drain
jump poll
"""


def bound(words, cycles):
    """Check encoded instructions, including the poll and drain loops."""
    if cycles not in (2, 3):
        raise ValueError("unknown pipeline")
    prefix = assemble(POLL)
    final = len(words)-4
    suffix = [0x6008, 0x4001, (final<<16) | 0x9000 | (final&63), 0x8100]
    if words[:3]!=prefix or words[final:]!=suffix or final<=4:
        raise ValueError("missing poll or drain loop")
    published = False
    for i,w in enumerate(words[3:final],3):
        op = w>>12
        if op==0x4000 and not published:
            published = True
        elif op==0x8000 and published and i==final-1:
            # A pending edge can just miss the read. Wait up to three
            # instructions, then the mask and branch, then the whole body.
            worst = cycles*(3+2+final-3)
            if worst>48:
                raise ValueError(f"decision at clock {worst} misses the 48-clock limit")
            return worst
        elif not (1<=op<=5 or (op==6 and (w&511) in (6,7))):
            raise ValueError(f"instruction {i} cannot run in a bounded policy")
    raise ValueError("policy must publish a tag and finish with approve")


def compile_source(text, policy=False, cycles=3):
    if len(text)>65536:
        raise ValueError("source exceeds 65536 characters")
    module = ast.parse(text)
    compiler = WideCompiler(module)
    lines = compiler.lines
    if policy:
        if lines[-1]!="halt":
            raise ValueError("policy must fall through")
        # Remove the compiler-generated stop. Reject undefined values
        # instead of depending on the polling register or previous packet.
        defined = set()
        for node in module.body:
            if not isinstance(node,(ast.Assign,ast.Expr)):
                raise ValueError("expected straight-line assignments and actions")
            for part in ast.walk(node.value):
                if isinstance(part,ast.Call) and part.func.id not in (
                        "fieldhi","fieldlo","publish","approve","reverse","rol","ror","swap","fold"):
                    raise ValueError("policy may only read the selected field")
                if isinstance(part,ast.Name) and part.id in compiler.variable and part.id not in defined:
                    raise ValueError("read before assignment")
            if isinstance(node,ast.Assign):
                defined.add(node.targets[0].id)
        source = POLL+"\n".join(lines[:-1])+"\n"+DRAIN
        bound(assemble(source),cycles)
    else:
        source = "\n".join(lines)+"\n"
        assemble(source)
    return source


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source",type=Path)
    cli.add_argument("--policy",action="store_true")
    cli.add_argument("--cycles",type=int,choices=(2,3),default=3)
    args = cli.parse_args()
    source = compile_source(args.source.read_text(),args.policy,args.cycles)
    if args.policy:
        print("Worst decision clock",bound(assemble(source),args.cycles),file=sys.stderr)
    print(source,end="")
