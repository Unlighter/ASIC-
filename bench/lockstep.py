# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Processor reference model and differential runner.

"""Differential test for the 32 instruction encodings of one Signum engine."""
import argparse
from collections import Counter
from dataclasses import dataclass, field
import json
from pathlib import Path
from random import Random
import subprocess


WORK = Path("build/bench/lockstep").resolve()


def join(*fields):
    result = 0
    for value, bits in fields:
        if not 0 <= value < 1 << bits:
            raise ValueError((value, bits))
        result = (result << bits) | value
    return result


def alu(op, a, b):
    value = (b, a+b, a-b, a^b, a&b, a|b, 2*a, a//2,
             (a<<4)|(a>>4), int(a<b), int(a==b), (a<<1)|(a>>7),
             (a>>1)|(a<<7), (a<<1) ^ (b if a>=128 else 0),
             int(f"{a:08b}"[::-1], 2), ~a)[op]
    return value & 255


@dataclass
class Core:
    active: int = 0
    trap: int = 0
    mark: int = 0
    drive: int = 0
    pc: int = 0
    saved: int = 0
    reason: int = 0
    errors: int = 0
    shift: int = 0
    crc: int = 0
    poly: int = 0
    age: int = 0
    pause: int = 0
    regs: list = field(default_factory=lambda: [0]*8)

    def snapshot(self):
        return join((self.active,1), (self.trap,1), (self.mark,1), (self.drive,4),
                    (self.pc,8), (self.saved,8), (self.reason,8), (self.errors,8),
                    (self.shift,8), (self.crc,32), (self.poly,32), (self.age,12),
                    (self.pause,12), *((v,8) for v in reversed(self.regs)))

    def clock(self, word, pins, byte, grants, entry, handler, size, commands, tally):
        reset, stop, launch = commands & 4, commands & 2, commands & 1
        op, d = word >> 27, word >> 24 & 7
        imm, target = word & 255, word >> 8 & 255
        pin, goal = pins >> d & 1, word >> 20 & 1
        x, y = self.regs[d], self.regs[word >> 21 & 7]
        stalled = {12: not grants & 8, 13: not grants & 4, 14: pin != goal,
                   28: not grants & 2, 29: not grants & 1}.get(op, False)
        if reset or stop or not self.active:
            self.age = self.pause = 0
            if reset or (launch and not self.active):
                # A stopped engine with START and STOP together clears its
                # registers but STOP suppresses the fetch of the entry PC.
                held_pc = self.pc
                self.__init__()
                if not reset and stop:
                    self.pc = held_pc
            if launch and not (reset or stop):
                self.active, self.pc = 1, entry
                tally["start"] += 1
            else:
                self.active = self.trap = self.mark = self.drive = 0
            return 0
        if self.pause:
            self.pause -= 1
            return 0
        tally[f"opcode {op:02d}"] += 1
        fault = None
        if self.pc >= size:
            fault = 1
        elif op == 31:
            fault = 2
        elif op == 24:
            fault = imm
        elif op == 27 and pin != goal:
            fault = 3
        elif stalled:
            self.age += 1
            if self.age < (word & 4095)+1:
                tally["stall"] += 1
                return 0
            fault = 128+op
            tally["timeout"] += 1
        self.age = 0
        if fault is not None:
            self.reason, self.saved = fault, self.pc
            self.errors = min(255,self.errors+1)
            self.mark = self.drive = 0
            if not self.trap and handler != 255 and handler < size:
                self.pc, self.trap = handler, 1
                tally["caught"] += 1
            else:
                self.active = self.trap = 0
                tally["uncaught"] += 1
            return 0
        if op == 0:
            self.active = self.trap = self.mark = self.drive = 0
            return 0
        self.pc = (self.pc+1) & 255
        if 1 <= op <= 4:
            self.regs[d] = (imm, x+imm, x^imm, x&imm)[op-1] & 255
        elif op == 5:
            tally[f"alu {imm%16:02d}"] += 1
            self.regs[d] = alu(imm%16, x, y)
        elif op == 6:
            ports = [pins,self.shift,self.reason,self.saved,self.errors,self.drive,self.trap,0]
            self.regs[d] = (ports + list(self.crc.to_bytes(4,"little")) + [0]*4)[imm%16]
        elif op == 7:
            self.drive = (x if goal else imm) % 16
        elif 8 <= op <= 11:
            if op == 10:
                self.regs[d] = (x-1) & 255
            if (goal or x == 0, x != 0, self.regs[d] != 0, x & (1 << (word>>16 & 7)))[op-8]:
                self.pc = target
        elif op == 12:
            self.regs[d] = byte
        elif op == 15:
            self.pause = word & 4095
        elif op == 16:
            self.poly = (self.poly*256 + imm) % 2**32
        elif op == 17:
            self.crc = (self.crc*256 + imm) % 2**32
        elif op == 18:
            self.shift = x
        elif op == 19:
            self.mark = imm & 1
        elif 20 <= op <= 23:
            self.pc = imm if pin else target
            self.drive = word >> (16 if pin else 20) & 15
            if op in (21,22):
                bit = pin if op == 21 else self.drive & 1
                carry = (self.crc >> 31) != bit
                self.crc = self.crc*2 % 2**32
                if carry:
                    self.crc ^= self.poly
            if op != 20:
                self.shift = (2*self.shift + (pin if op == 21 else 0)) % 256
        elif op == 25:
            self.trap, self.pc = 0, target
            tally["recover"] += 1
        elif op == 26:
            self.pc = imm if pin else target
        elif op == 30:
            self.regs[d] = (2*x + (pins >> (imm%8) & 1)) % 256
        return {12:4,13:8,28:2,29:1}.get(op,0)


def scenarios(random, cpu):
    # First saturate the error register with a two-word trap/recovery loop.
    yield 0,1,2,1,0
    for _ in range(520):
        yield 0,1,2,0,(24 << 27 | 77) if cpu.pc == 0 else 25 << 27
    if cpu.errors != 255:
        raise AssertionError("fault count wrapped")
    for _ in range(512):
        size = random.choice([64, 127, 255, 256, 256])
        entry = random.randrange(size)
        handler = random.choice([255, random.randrange(size)])
        program = []
        for _ in range(256):
            word = random.getrandbits(32)
            if word >> 27 in (12,13,14,15,28,29):
                word = (word & ~4095) | random.randrange(8)
            program.append(word)
        for i in range(128):
            commands = 4 if not i else (1 if not cpu.active else 0)
            if random.randrange(32) == 0:
                commands = random.randrange(8)
            yield entry, handler, size, commands, program[cpu.pc]


def generate():
    rng, cpu, tally = Random(0x5249564554), Core(), Counter()
    with (WORK/"steps.txt").open("w") as out:
        for entry, handler, size, ctrl, word in scenarios(rng, cpu):
            pins, data, grants, probe = [rng.getrandbits(k) for k in (8,8,4,3)]
            stimulus = join((ctrl,3),(entry,8),(handler,8),(pins,8),(data,8),
                            (size,9),(grants,4),(word,32),(probe,3))
            oldpc = cpu.pc
            src, debug = cpu.regs[word >> 24 & 7], cpu.regs[probe]
            patch = int.from_bytes(cpu.regs[:4], "little")
            events = cpu.clock(word,pins,data,grants,entry,handler,size,ctrl,tally)
            addr = oldpc if ctrl & 4 else cpu.pc
            effect = join((addr,8),(src,8),(debug,8),(events,4),(patch,32))
            print(f"{stimulus:x} {effect:x} {cpu.snapshot():x}",file=out)
            tally["steps"] += 1
    for group, count in [("opcode",32),("alu",16)]:
        if any(tally[f"{group} {i:02d}"] == 0 for i in range(count)):
            raise AssertionError("unexercised "+group)
    (WORK/"visits.json").write_text(json.dumps(tally,sort_keys=True,indent=2)+"\n")
    return tally["steps"]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--coverage",action="store_true")
    args = cli.parse_args()
    WORK.mkdir(parents=True,exist_ok=True)
    count = generate()
    files = [str(Path(f).resolve()) for f in
             ("src/control.v","src/engine.v","src/primitives.v","bench/step.v")]
    if args.coverage:
        subprocess.run(["verilator","--cc", "--timing", "--timescale", "1ns/1ps", "--coverage", "--exe", "--build",
                        "-j", "2", str(Path("bench/coverage.cpp").resolve()),
                        "--top-module","step",*files],cwd=WORK,check=True)
        cmd = ["obj_dir/Vstep"]
    else:
        subprocess.run(["iverilog","-g2012","-s","step","-o","run",*files],cwd=WORK,check=True)
        cmd = ["vvp","run"]
    p = subprocess.run(cmd,cwd=WORK,text=True,stdout=subprocess.PIPE)
    print(p.stdout)
    if p.returncode or f"{count} processor steps matched" not in p.stdout:
        raise SystemExit("lockstep discrepancy or incomplete input")
    expected = Path("evidence/visits.json")
    if (WORK/"visits.json").read_bytes() != expected.read_bytes():
        raise SystemExit("the seeded instruction distribution has changed")
    if args.coverage:
        subprocess.run(["verilator_coverage", "--write-info", "coverage.info",
                        "coverage.dat"], cwd=WORK, check=True)
        # Keep raw per-point data for separate line, branch and toggle analysis.
        # LCOV aggregates several kinds of counters on a given source line.
        report = (WORK/"coverage.info").read_text()
        for name in ("control.v", "engine.v", "primitives.v"):
            source = str(Path("src", name).resolve())
            if "SF:" + source + "\n" not in report:
                raise SystemExit("missing coverage for " + source)
