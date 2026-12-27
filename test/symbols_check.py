"""Recheck every generated state edge, emit Lean cases and classify edits."""
from copy import deepcopy
import csv
from pathlib import Path
from random import Random

from checkword import CRC, program
from relay import assemble
from router_model import Router
from symbols import NAMES, pair, compile_table, counterexample


def all_edges(table):
    """Run through both wait instructions and compare the edge and target."""
    words = assemble(compile_table(table))
    for s,row in enumerate(table):
        for b,(target,out) in enumerate(row):
            for low in (16,19):
                cpu = Router()
                cpu.pc = 5*s
                cpu.regs = [213]*8
                cpu.pads = 6
                trace = []
                for tick in range(low+100):
                    pins = (b<<1) + int(low<=tick<low+43)
                    cpu.step(words[cpu.pc],probe=pins)
                    trace.append(cpu.pads)
                pulses = [k for k in range(1,len(trace)) if trace[k]&1 and not trace[k-1]&1]
                got = "".join(str(trace[k]>>1&1) for k in pulses)
                if trace[-1]&4:
                    assert not pulses
                    got = "!"
                assert got==out and cpu.pc==target*5+1 and cpu.executing,(s,b,out,got,cpu.pc)


def observe(table, state, seq):
    result = ""
    for x in seq:
        state,part = table[state][int(x)]
        result += part
    return state,result


def difference(a,b):
    """Shortest prefix distinguishing output on unrestricted binary input."""
    seen = {(0,0)}
    todo = [(0,0,"")]
    for i,j,prefix in todo:
        for k in range(2):
            u,x = a[i][k]
            v,y = b[j][k]
            if x!=y:
                return prefix+str(k)
            if (u,v) not in seen:
                seen.add((u,v))
                todo.append((u,v,prefix+str(k)))
    return None


def mutations(name,tx,rx):
    for i,row in enumerate(rx):
        for b,(dest,part) in enumerate(row):
            edits = [(dest,v) for v in ("","0","1","!") if v!=part]
            edits.extend((s,part) for s in range(len(rx)) if s!=dest)
            for state,value in edits:
                changed = deepcopy(rx)
                changed[i][b] = state,value
                data,_ = counterexample(tx,changed)
                wire = difference(rx,changed)
                kind = "payload" if data is not None else "wire" if wire is not None else "equivalent"
                yield [name,i,b,state,value,kind,data,wire]


def emit(t):
    def edge(d,out):
        x = "none" if out=="!" else "some ["+",".join("true" if b=="1" else "false" for b in out)+"]"
        return f"({d},{x})"
    return "["+",".join(f"({edge(*a)},{edge(*b)})" for a,b in t)+"]"


def theorem(name, tx, rx):
    pairs = [(0,0)]
    for i,j in pairs:
        for x,(a,wire) in enumerate(tx[i]):
            b,got = observe(rx,j,wire)
            assert got==str(x)
            if (a,b) not in pairs:
                pairs.append((a,b))
    return f"""
def {name}Tx : Table := {emit(tx)}
def {name}Rx : Table := {emit(rx)}
theorem {name}Correct : Roundtrip {name}Tx {name}Rx :=
  sound _ _ {pairs} (by decide)
#print axioms {name}Correct
"""


def verify_crc():
    rng = Random(232323)
    for width in range(1,33):
        for reflection in (False,True):
            limit = (1<<width)-1
            poly = rng.getrandbits(width)|1
            init,final = rng.getrandbits(width),rng.getrandbits(width)
            data = rng.randbytes(19)
            # Independent bit-serial arithmetic, without padding to byte boundaries.
            state = init
            for byte in data:
                for shift in (range(8) if reflection else reversed(range(8))):
                    mix = (state>>(width-1)) ^ ((byte>>shift)&1)
                    state = ((state<<1)&limit) ^ (poly if mix else 0)
            digest = (int(f"{state:0{width}b}"[::-1],2) if reflection else state)^final
            spec = CRC(width,poly,init,reflection,final,digest)
            words = assemble(program(spec))
            cpu = Router()
            for _ in range(18):
                cpu.step(words[cpu.pc])
            for record in (data, data[:-1]+bytes([data[-1]^1]), data):
                for i,b in enumerate(spec.bits(record)):
                    for tick in range(108):
                        pins = (b<<1) | int(tick<44) | (int(i==len(record)*8-1)<<2)
                        cpu.step(words[cpu.pc],probe=pins)
                assert cpu.pads==(3 if record==data else 5),(width,cpu.pads)
            assert cpu.regs[6:]==[3,1]
    print("Widths 1..32 passed in both bit orders")


if __name__=="__main__":
    build = Path("build")
    build.mkdir(exist_ok=True)
    proof = Path("formal/Symbols.lean").read_text()
    rows = []
    for name in NAMES:
        tx,rx = pair(name)
        all_edges(tx)
        all_edges(rx)
        assert counterexample(tx,rx)[0] is None
        proof += theorem(name,tx,rx)
        rows.extend(mutations(name,tx,rx))
        print(name,"words",len(assemble(compile_table(tx))),len(assemble(compile_table(rx))))
    (build/"Symbols.lean").write_text(proof+"\nend Symbols\n")
    with (build/"decoder-edits.csv").open("w",newline="") as handle:
        w = csv.writer(handle,lineterminator="\n")
        w.writerow(["code","state","bit","new_state","new_output","class","payload","wire"])
        w.writerows(rows)
    for label in ("payload","wire","equivalent"):
        print(label,sum(row[5]==label for row in rows))
    verify_crc()
