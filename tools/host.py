# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - SPI framing and host transactions.

"""Dependency-free SPI host. Usable with MicroPython machine.SPI or a mock."""


def packet(op, data):
    if not (0 <= op <= 255 and 0 <= data <= 65535):
        raise ValueError("command out of range")
    raw = bytearray((op, data >> 8, data & 255, 0))
    crc = 0
    for byte in raw[:3]:
        for i in range(7, -1, -1):
            carry = ((byte >> i) ^ (crc >> 7)) & 1
            crc = ((crc << 1) & 255) ^ (7 * carry)
    raw[3] = crc
    return raw


class Port:
    def __init__(self, spi, select, wait_us):
        self.spi = spi
        self.cs = select
        self.sleep = wait_us
        self.cs(1)

    def exchange(self, op, data=0):
        tx = packet(op, data)
        rx = bytearray(4)
        self.cs(0)
        try:
            self.sleep(2)
            self.spi.write_readinto(tx, rx)
            self.sleep(2)
        finally:
            self.cs(1)
            self.sleep(2)
        return (rx[0] << 8) | rx[1]

    def command(self, lane, op, data=0, expect=None):
        if lane not in (0, 1) or not 0 <= op <= 12:
            raise ValueError("bad address")
        self.exchange((lane << 7) | op, data)
        answer = self.exchange(0)
        if expect is not None and answer != expect:
            raise OSError("unexpected response", op, answer)
        return answer

    def load(self, lane, image, fresh=False):
        if len(image) != 65 or image[0] > 15:
            raise ValueError("invalid bank")
        if fresh:
            self.command(lane, 4, expect=0x5a04)
        prev = self.command(lane, 9) >> 8
        self.command(lane, 1, expect=0x5a01)
        for i in range(32):
            self.command(lane, 2, (image[2*i+1] << 8) | image[2*i+2], i)
        self.command(lane, 3, image[0], 0x5a03)
        for _ in range(256):
            if self.command(lane, 9) >> 8 == ((prev + 1) & 255):
                return (prev + 1) & 127
        raise OSError("bank exchange timed out")

    def push(self, lane, byte):
        if not 0 <= byte <= 255:
            raise ValueError("expected one byte")
        self.command(lane, 5, byte, 0x5a05)

    def pop(self, lane):
        result = self.command(lane, 6)
        if result == 0xe006:
            return None
        if result & 0x8000:
            raise OSError("read failed", result)
        return (result >> 8, result & 255)


class Witness:
    """Access the independent recorder. All methods use a shared Port."""

    def __init__(self, port):
        self.port = port

    def _request(self, op, arg=0, expect=None):
        self.port.exchange(0x20 + op, arg)
        result = self.port.exchange(0)
        if expect is not None and result != expect:
            raise OSError("Witness command rejected", op, result)
        return result

    def clear(self):
        self._request(0, expect=0x5a20)

    def stop(self):
        self._request(9, expect=0x5a29)

    def capture(self):
        self._request(2, expect=0x5a22)

    def status(self):
        word = self._request(6)
        return dict(owns=word >> 15, phase=(word >> 12) & 7,
                    fault=(word >> 9) & 7, mode=(word >> 7) & 3,
                    size=word & 127)

    def mismatch(self):
        error = self._request(7)
        return (error >> 8, self._request(8), (error >> 4) & 15, error & 15)

    def passes(self):
        return self._request(10)

    def read(self):
        state = self.status()
        if state["phase"] or state["fault"] == 1:
            raise ValueError("busy or truncated capture")
        return [self._request(5, i) for i in range(state["size"])]

    def append(self, words):
        state = self.status()
        n = state["size"]
        if state["phase"] or state["fault"] == 1 or n + len(words) > 64:
            raise ValueError("busy, truncated or insufficient capacity")
        if any(type(w) is not int or not 0 <= w <= 65535 for w in words):
            raise ValueError("invalid run")
        for i, word in enumerate(words):
            self._request(1, word, n+i)

    def play(self, repeat=False):
        self._request(3, 128 if repeat else 0, 0x5a23)

    def match(self, split, mask=15, repeat=False):
        if not 1 <= split <= 64 or not 1 <= mask <= 15:
            raise ValueError("split or mask outside encoding")
        self._request(4, (mask << 12) | (128 if repeat else 0) | split, 0x5a24)


class Link:
    """Hardware codecs. Supply a constant clock before enabling a mode."""

    def __init__(self, port):
        self.port = port

    def _command(self, reg, value=0):
        self.port.exchange(0x30 + reg, value)
        result = self.port.exchange(0)
        if reg <= 7 and result != 0x5a30 + reg:
            raise OSError("link command rejected", reg, result)
        return result

    def release(self):
        self._command(0)

    def usb(self, vendor, product):
        if not 0 <= vendor <= 65535 or not 0 <= product <= 65535:
            raise ValueError("invalid USB identifier")
        self._command(1, vendor)
        self._command(2, product)
        self._command(0, 1)

    def ethernet(self, reply, kind=0x88b5, offset=14, value=0, mask=0):
        """Replace the idle Witness store. Supply DA through padding, no FCS."""
        if not 60 <= len(reply) <= 128 or len(reply) % 2:
            raise ValueError("reply must be 60..128 bytes and even")
        if not 0 <= offset <= 1512 or any(not 0 <= n <= 65535 for n in (kind, value, mask)):
            raise ValueError("invalid Ethernet predicate")
        words = [(a << 8) | b for a, b in zip(reply[::2], reply[1::2])]
        w = Witness(self.port)
        if w.status()["phase"]:
            raise ValueError("stop Witness before replacing its store")
        for reg, arg in enumerate((kind, offset, value, mask), 3):
            self._command(reg, arg)
        w.clear()
        w.append(words)
        self._command(0, 2)

    def transmit(self):
        self._command(7)

    def status(self):
        mode = self._command(10) & 3
        state = self._command(8)
        if mode == 1:
            return dict(mode="usb", address=state & 127, driving=bool(state & 128),
                        configured=bool(state & 256), stage=state >> 9 & 7, rejected=state >> 12)
        if mode == 2:
            return dict(mode="ethernet", hits=state >> 8, result=state >> 4 & 15,
                        carrier=bool(state & 8), queued=bool(state & 4),
                        sending=bool(state & 2), gap=bool(state & 1), field=self._command(9))
        if mode == 3:
            return dict(mode="relay", halted=bool(state & 32768), pc=state & 63,
                        executing=bool(state & 16384), blocked=bool(state & 8192),
                        delaying=bool(state & 4096), opcode=state >> 8 & 15)
        return dict(mode="off")

    def relay(self, image):
        """Load a 128-byte router image when the third port is free."""
        if len(image) != 128:
            raise ValueError("expected 64 big-endian words")
        w = Witness(self.port)
        if self._command(10) & 3 or w.status()["phase"]:
            raise ValueError("port in use")
        w.clear()
        w.append([(a << 8) | b for a, b in zip(image[::2], image[1::2])])
        self._command(0, 3)

    def register(self, index):
        if not 0 <= index < 8 or self._command(10) & 3 != 3:
            raise ValueError("invalid or inactive router register")
        return self._command(9, index)
