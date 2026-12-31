# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Timing programs for the ten wire formats.

"""Generate station programs from timed digital levels. No preloaded trace player."""
from dataclasses import dataclass
from itertools import groupby


@dataclass
class Case:
    hz: int
    levels: list
    decoder: str
    note: str
    pullup: int = 0

    def sources(self):
        # Each station owns two pins. Two independent streams also allow a
        # word-select edge on the very same system clock as a BCLK edge.
        width = len(self.levels[0])
        if any(len(row) != width or set(row) - set("01z") for row in self.levels):
            raise ValueError("inconsistent pin vector")
        code = []
        for lane in range(0, width, 2):
            stream = (row[::-1][lane:lane+2][::-1].rjust(2, "z") for row in self.levels)
            lines = []
            for pads, run in groupby(stream):
                lines.append(f"drive {pads}")
                remaining = sum(1 for _ in run) - 1
                while remaining:
                    step = min(remaining, 4096)
                    lines.append(f"delay {step}")
                    remaining -= step
            code.append("\n".join(lines + ["halt"]) + "\n")
        return code


def msb(value, width):
    return [(value >> k) & 1 for k in reversed(range(width))]


def odd_frame(x):
    return [0] + msb(x, 8)[::-1] + [1 ^ (x.bit_count() & 1), 1]


def ps2(a, b, c):
    # Both pads are open drain. Change data halfway through clock-high.
    pins = ["zz"] * 120
    for byte in (a, b):
        for bit in odd_frame(byte):
            wire = "z" if bit else "0"
            pins += ["z"+wire]*20 + ["0"+wire]*40 + ["z"+wire]*20
        pins += ["zz"] * 120
    return Case(1_000_000, pins, "ps2:clk=1:data=0",
                "UIO0 data, UIO1 clock. Two device bytes at 12.5 kHz with pull-ups.", 3)


def i2s(a, b, c):
    # Change WS one bit before the next MSB, including the initial lead bit.
    words = (a << 8 | c, b << 8 | (c ^ 255))
    pins = ["100"]*8
    for i, bit in enumerate([0]+msb(words[0], 16)+msb(words[1], 16)):
        ws = int(16 <= i < 32)
        pins += [f"{ws}0{bit}"]*4 + [f"{ws}1{bit}"]*4
    pins += ["000"]*12
    return Case(12_288_000, pins, "i2s:sck=1:ws=2:sd=0",
                "Two 16-bit test words. UIO0 SD, UIO1 SCK, UIO2 WS. 1.536 MHz bit clock.")


def rgb_led_ws281x(a, b, c):
    pins = ["0"]*6400
    for byte in (a, b, c):
        for bit in msb(byte, 8):
            high = 16 if bit else 8
            pins += ["1"]*high + ["0"]*(25-high)
    return Case(20_000_000, pins + ["0"]*6400, "rgb_led_ws281x:din=0",
                "UIO0 sends one 800 kbit/s GRB pixel between 320 µs reset intervals.")


def qi(a, b, c):
    pins = ["0"] * 150
    level = 0
    stream = [1]*16 + odd_frame(1) + odd_frame(a) + odd_frame(a ^ 1)
    for bit in stream:
        level ^= 1
        pins += [str(level)] * 50
        level ^= bit
        pins += [str(level)] * 50
    pins += [str(level ^ 1)] * 300
    return Case(200_000, pins, "qi:qi=0",
                "UIO0 carries a 2 kbit/s differential bi-phase signal strength packet.")


def ir_nec(a, b, c):
    pins = ["1"]*800 + ["0"]*1440 + ["1"]*720
    for byte in (a, a ^ 255, b, b ^ 255):
        for bit in msb(byte, 8)[::-1]:
            pins += ["0"]*90 + ["1"]*(270 if bit else 90)
    return Case(160_000, pins + ["0"]*90 + ["1"]*1600, "ir_nec:ir=0",
                "UIO0 is the active-low demodulated NEC envelope with complemented bytes.")


def ir_rc5(a, b, c):
    pins = ["1"]*500
    for bit in [1, 1, c & 1] + msb(a, 5) + msb(b, 6):
        pins += [str(bit)]*160 + [str(1-bit)]*160
    return Case(180_000, pins + ["1"]*1200, "ir_rc5:ir=0",
                "UIO0 is the demodulated RC-5 envelope. Toggle comes from the last byte.")


def dali(a, b, c):
    pins = ["1"]*1000
    for bit in [1] + msb((a & 63) << 1, 8) + msb(b, 8):
        pins += [str(1-bit)]*100 + [str(bit)]*100
    return Case(240_000, pins + ["1"]*1400, "dali:dali=0",
                "UIO0 sends an individual direct arc power command at 1200 bit/s.")


def dmx512(a, b, c):
    pins = ["1"]*60 + ["0"]*400 + ["1"]*48
    for byte in (0, a, b, c):
        for bit in [0] + msb(byte, 8)[::-1] + [1, 1]:
            pins += [str(bit)]*16
        pins += ["1"]*16  # Four microseconds of mark between slots.
    return Case(4_000_000, pins + ["1"]*4000, "dmx512:dmx=0",
                "UIO0 sends a 100 µs break, 12 µs mark, null start code and three 8N2 slots.")


def cec(a, b, c):
    packet = (0x4f, 0x89, a, b)
    pins = ["z"]*1600 + ["0"]*370 + ["z"]*80
    for i, byte in enumerate(packet):
        # A live bus could pull the final ACK slot low to reject broadcast.
        for bit in msb(byte, 8) + [int(i == len(packet)-1), 1]:
            low = 60 if bit else 150
            pins += ["0"]*low + ["z"]*(240-low)
    return Case(100_000, pins+["z"]*1600, "cec:cec=0",
                "UIO0 open-drain broadcast with Vendor Command bytes. No follower or arbitration.", 1)


def mdio(a, b, c):
    # Clause 22, PHY address 1, vendor register 16, write turnaround 10.
    bits = [1]*32 + msb(5, 4) + msb(1, 5) + msb(16, 5) + [1, 0]
    pins = ["0z"]*8
    for bit in bits + msb(a, 8) + msb(b, 8):
        pins += [f"0{bit}", f"1{bit}"]
    return Case(2_500_000, pins+["0z"]*8, "mdio:mdc=1:mdio=0",
                "UIO1 MDC at 1.25 MHz, UIO0 MDIO. Clause 22 write to PHY 1, register 16.")


FORMATS = {f.__name__: f for f in (ps2, i2s, rgb_led_ws281x, qi, ir_nec, ir_rc5,
                                    dali, dmx512, cec, mdio)}
