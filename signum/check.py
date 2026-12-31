# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Program, encoding and control-flow checks.

"""Host-side checks including both paths through every generated row."""
from asm import assemble
from driver import apply, load
from read_register import source
from stream import compile_table, check
from symbols import NAMES, pair


def rejects(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("invalid input accepted")


for bad in ("", "li r8 0", "add r1", "drive 22", "delay 4097", "wait 3 0 0",
            "a: halt\na: halt", "jump end\nend:", ".entry 1\nhalt", ".seed -1",
            "jump 256", "expect 1 2", "bit r2 8 0", "recv r1 -1", "fork 8 0 0",
            "halt\n"*257, ".trap 255\n"+"halt\n"*256):
    rejects(lambda: assemble(bad))
count = 0
for name in NAMES:
    for table in pair(name):
        words = compile_table(table).words
        for i in range(10, len(words)):
            for bit in (0, 8, 16, 20, 27):
                altered = list(words)
                altered[i] ^= 1 << bit
                rejects(lambda: check(table, altered))
                count += 1


class Loopback:
    reply = 0x5249

    def exchange(self, command, data=0):
        old = self.reply
        self.reply = 0x5a00 + command
        return old


program = assemble(".entry begin\n.trap err\nbegin: li r3 0x45\nerr: halt")
writes = list(load(1,program))
assert writes == [(17,0),(20,256),(18,69),(19,0x0b00),(18,0),(19,0)]
apply(Loopback(),writes)
print(f"{len(NAMES)*2} streaming images checked, {count} corrupted branch and action fields rejected")

for args in [(7,0,1), (0x78,0,1), (8,256,1), (8,-1,1), (8,0,0), (8,0,5)]:
    rejects(lambda: source(*args))
for target in (8,0x52,0x77):
    for length in range(1,5):
        for forward in (True,False):
            code = source(target,0xff,length,forward)
            assert code.count("send ") == (length if forward else 0)
            assert len(assemble(code).words) <= 256
