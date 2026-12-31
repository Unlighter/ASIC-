# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Cycle model of the Relay processor.

"""One system clock of the Relay processor. The peer supplies queue replies."""
class Router:
    def __init__(self):
        self.pc = self.ir = self.pads = self.ticks = self.delay = 0
        self.executing = self.halted = False
        self.regs = [0]*8

    def request(self):
        if self.executing and self.ir >> 13 == 6:
            return self.ir >> 8 & 1, self.ir >> 12 == 13, self.regs[self.ir >> 9 & 7]

    def step(self, word, probe=0, pins=0, flags=0, response=0, host=False, reset=False):
        if reset:
            self.__init__()
            return
        if self.halted:
            return
        time = self.ticks
        self.ticks = (time + 1) & 65535
        if self.delay:
            self.delay -= 1
            return
        if not self.executing:
            self.ir = word
            self.executing = True
            return
        i = self.ir
        op, d, k = i >> 12, i >> 9 & 7, i & 255
        x, y = self.regs[d], self.regs[i >> 5 & 7]
        if op in (12, 13) and (host or response >= 32768):
            return
        if op == 14 and (probe >> d & 1) != (i >> 8 & 1):
            return
        self.executing = False
        self.pc = (self.pc+1) % 64
        if op == 0:
            self.delay = i
            if i == 0:
                self.pads = 0
                self.halted = True
        elif op < 5:
            x = [0, k, x+k, x^k, x&k][op]
        elif op == 5:
            x = (y, x+y, x-y, x^y, x&y, x|y, 2*x, x//2, (x%16)*16+x//16,
                 int(x<y), int(x==y), x*2+x//128, x//2+(x%2)*128,
                 (2*x) ^ (y if x>=128 else 0), int(f"{x:08b}"[::-1],2), 255-x)[i%16]
        elif op == 6:
            x = (probe, pins, flags, time, time>>8, self.pads, 0, 0)[k%8]
        elif op == 7:
            value = k>>4 if i&256 else x
            self.pads ^= (self.pads ^ value) & k & 15
        elif op <= 11:
            if op == 10:
                x = (x-1)%256
            if (not x or i&256, x, x, x & (1 << (i>>6 & 7)))[op-8]:
                self.pc = k%64
        elif op == 12:
            x = response
        elif op == 15:
            bit = probe >> (i%8) & 1
            x = x//2 + bit*128 if i&256 else 2*x + bit
        self.regs[d] = x%256

    def snapshot(self):
        packed = int.from_bytes(bytes(self.regs[::-1]), 'big')
        for v, width in ((self.ir,16),(self.ticks,16),(self.pc,6),(self.executing,1),
                         (self.halted,1),(self.delay,12),(self.pads,4)):
            packed = packed << width | v
        return packed
