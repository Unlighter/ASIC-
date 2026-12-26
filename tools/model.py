"""Cycle reference. Pins are already synchronized at this boundary."""
from collections import deque


class Engine:
    def __init__(self):
        self.tx, self.rx = deque(), deque()
        self.image = self.pending = None
        self.staging = None
        self.epoch = self.saved = 0
        self.reset_frame()
        self.drive = self.oe = self.fault = self.duration = 0

    def reset_frame(self):
        self.pc = self.delay = self.age = self.used = 0
        self.x = self.y = self.count = 0
        self.reserved = False

    @property
    def running(self):
        return self.image is not None and not self.fault

    def output(self, states, values):
        self.drive = values & ~self.image.od
        self.oe = states & ~(values & self.image.od)

    def pin(self, pin, value):
        bit = 1 << pin
        self.output(self.oe | bit, (self.drive & ~bit) | value << pin)

    def abort(self, reason):
        self.fault = reason
        self.duration = self.used
        self.oe = self.drive = 0

    def step(self, pins, op=None, arg=0):
        from rivet import Image
        if op == 4:
            self.__init__()
            return
        can_push, can_pop = len(self.tx) < 4, bool(self.rx)
        if self.pending and (not self.running or self.pc == 0):
            self.reset_frame()
            self.saved = 0
            self.epoch = (self.epoch + 1) % 256
            self.image, self.pending = self.pending, None
            self.fault = self.drive = self.oe = self.duration = 0
        else:
            if self.running:
                self.execute(pins)
            if op == 1 and self.pending is None:
                self.staging = []
            elif op == 2 and self.staging is not None and len(self.staging) < 32:
                self.staging.append(arg)
            elif op == 3 and self.staging is not None and len(self.staging) == 32:
                self.pending = Image(arg & 15, tuple(self.staging))
                self.staging = None
        if op == 5 and can_push:
            self.tx.append(arg & 255)
        elif op == 6 and can_pop:
            self.rx.popleft()

    def execute(self, pins):
        word = self.image.words[self.pc]
        opcode, pin = word >> 12, (word >> 10) & 3
        flag = (word >> 9) & 1
        sample = (pins >> pin) & 1
        if self.pc == 0:
            if opcode:
                return self.abort(1)
            self.output((word >> 4) & 15, word & 15)
            if word & 256 and not self.tx or word & 512 and len(self.rx) == 4:
                return
            self.reset_frame()
            self.reserved = bool(word & 512)
            if word & 256:
                self.x = self.tx.popleft()
            self.pc = 1
            return
        if self.used == 65535:
            return self.abort(2)
        if self.delay:
            self.delay -= 1
            self.used += 1
            return

        dest, previous = word & 31, self.pc
        following = (previous + 1) % 32
        if opcode == 0:
            return self.abort(1)
        if opcode == 1:
            self.output((word >> 4) & 15, word & 15)
            self.delay = (word >> 8) & 15
        elif opcode == 2:
            self.delay = word & 4095
        elif opcode == 3 and sample != flag:
            if self.age >= word & 511:
                return self.abort(3)
            following = previous
        elif opcode == 4 and sample != flag:
            return self.abort(4)
        elif opcode == 5:
            self.pin(pin, self.x & 1 if flag else self.x >> 7)
            self.x = self.x >> 1 if flag else self.x * 2 % 256
            self.delay = word & 511
        elif opcode == 6:
            self.y = self.y // 2 + 128 * sample if flag else (2*self.y + sample) % 256
            self.delay = word & 511
        elif opcode == 7:
            self.count = word & 255
        elif opcode == 8:
            if not self.count:
                return self.abort(5)
            self.count -= 1
            if self.count:
                following = dest
        elif opcode == 9 and word & 256:
            self.saved = self.y
        elif opcode == 9 and sample == flag or opcode == 10:
            following = dest
        elif opcode in (11, 15):
            if opcode == 11:
                if not self.reserved or len(self.rx) == 4:
                    return self.abort(6)
                self.rx.append((self.epoch % 128) * 256 + self.y)
            self.duration = self.used + 1
            following = 0
        elif opcode == 12:
            if word & 256:
                self.pin(pin, flag)
                self.delay = word & 255
            else:
                k = word % 256
                match (word >> 9) & 7:
                    case 0: self.x = k
                    case 1: self.y ^= k
                    case 2: self.y = (self.y + k) % 256
                    case 3: self.y &= k
                    case 4: self.x = self.y ^ k
                    case 5:
                        mix = (self.x ^ self.y) >= 128
                        self.x = self.x * 2 % 256
                        self.y = self.y * 2 % 256 ^ (k if mix else 0)
                    case 6: self.y = self.y * 16 % 256 + pins
                    case 7: self.y = self.saved ^ k
        elif opcode == 13:
            value = self.y if word & 256 else self.x
            if ((value >> ((word >> 5) & 7)) & 1) == flag:
                following = dest
        elif opcode == 14:
            if sample == flag:
                if self.age >= dest:
                    return self.abort(7)
                following = previous
            elif self.age < ((word >> 5) & 15):
                return self.abort(7)
        self.age = self.age + 1 if following == previous and opcode in (3, 14) else 0
        self.pc = following
        self.used += 1
