# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Cycle comparison for byte-stream programs.

"""Protocol peers drive the Python model, then Icarus checks every cycle."""
from collections import deque
from pathlib import Path
import json
from random import Random
from relay import assemble, image
from router_model import Router


class Fixture:
    def __init__(self, stream, source="halt", a=(), b=()):
        self.file = stream
        self.words = assemble(source)
        self.words += [0]*(64-len(self.words))
        self.queues = [deque(a),deque(b)]
        self.initial = [list(q) for q in self.queues]
        self.levels = []
        self.elapsed = 0
        self.tx = [[],[]]
        self.cpu = Router()
        self.tick(reset=True)

    def tick(self, probe=0, pins=0, flags=0, host=False, full=False, reset=False, word=None):
        if not reset:
            if not self.levels or self.levels[-1][1] != probe:
                self.levels.append([self.elapsed,probe])
            self.elapsed += 1
        cpu = self.cpu
        if word is None:
            word = self.words[cpu.pc]
        response = 0
        if cpu.request() and not (host or reset):
            lane, writing, data = cpu.request()
            if writing:
                if not full:
                    self.tx[lane].append(data)
                response = 0xe005 if full else 0x5a05
            else:
                q = self.queues[lane]
                response = 0x100 | q.popleft() if q else 0xe006
        cpu.step(word, probe, pins, flags, response, host, reset)
        index = cpu.ticks % 8
        stim = (index<<53 | reset<<52 | host<<51 | word<<35 | probe<<30 |
                pins<<22 | flags<<16 | response)
        op, d = cpu.ir>>12, cpu.ir>>9 & 7
        request = bool(cpu.request()) and not (host or reset)
        blocked = ((op in (12,13) and (not request or response>=32768)) or
                   (op == 14 and probe>>d & 1 != cpu.ir>>8 & 1))
        status = (cpu.halted<<15 | cpu.executing<<14 | (blocked and cpu.executing)<<13 |
                  (cpu.delay>0)<<12 | op<<8 | cpu.pc)
        ports = (request<<34 | (cpu.ir>>8 & 1)<<33 | (op==13)<<32 |
                 cpu.regs[d]<<24 | status<<8 | cpu.regs[index])
        self.file.write(f"{stim:014x} {ports:09x}{cpu.snapshot():030x}\n")
        return cpu.pads


    def demo(self):
        return dict(input=self.initial, output=self.tx, probe=self.levels, ticks=self.elapsed)


examples = {}


def save_examples(name):
    Path(f"build/{name}.json").write_text(json.dumps(examples))


if __name__ == "__main__":
    golden = [0xc000,0xc200,0xc400,0x5403,0x5423,0x940b,
              0x5021,0xd100,0x2601,0x760f,0x8100,0x2801,0x8100]
    assert assemble(Path("examples/filters/bridge.rr").read_text()) == golden
    for bad in ["wait 5 0","li r8 1","in r5 0","send r0 z","jump lost","halt\n"*65,
                "delay 2","loop: jump loop\nloop: halt","out r0 16","addi r0 -1"]:
        try:
            assemble(bad)
        except ValueError:
            continue
        raise AssertionError(bad)
    rng = Random(54003)
    with Path("build/router.txt").open("w") as stream:
        case = Fixture(stream, a=range(256), b=range(256))
        used = set()
        ops = set()
        for clock in range(16000):
            cpu = case.cpu
            if cpu.executing:
                ops.add(cpu.ir >> 12)
                if cpu.ir >> 12 == 5:
                    used.add(cpu.ir%16)
            reset = cpu.halted or clock%257 == 0
            word = rng.randrange(65536)
            if word<4096:
                word %= 9
            case.tick(rng.randrange(32),rng.randrange(256),rng.randrange(64),
                      rng.randrange(6)==0,rng.randrange(4)==0,reset,word)
        assert used == ops == set(range(16))
        case = Fixture(stream, "jump last\n"+"halt\n"*62+"last: addi r3 1")
        for _ in range(260):
            case.tick()
        assert case.cpu.pc == 0 and case.cpu.regs[3]==65
        case = Fixture(stream, Path("examples/filters/bridge.rr").read_text(),[1,2,3])
        for n in range(100):
            case.tick(full=n<60,host=n%3==0)
            if n<60:
                assert not any(case.tx)
        assert case.tx == [[],[3]]
    for path in Path("examples/filters").glob("*.rr"):
        Path("build",path.stem+".relay").write_bytes(image(path.read_text()))
