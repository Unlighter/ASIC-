# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - UART, SPI and I2C bridge firmware.

"""A four-station UART to SPI exchange with simultaneous UART and I²C output."""
import argparse
from pathlib import Path

from pipeline import image

HZ = 50_000_000


def delay(ticks):
    if ticks < 1:
        raise ValueError("insufficient clocks")
    while ticks > 4096:
        yield "delay 4096"
        ticks -= 4096
    yield f"delay {ticks}"


def receive(baud):
    # Deadlines are relative to the detected start, including half-bit offsets.
    mid = [round(HZ*(2*i+1)/(2*baud)) for i in range(10)]
    rows = [".trap retry", "idle: fork 0 idle listen", "listen: fork 0 start listen",
            "start:", *delay(mid[0]-1), "expect 0 0"]
    for i in range(1,9):
        rows += [*delay(mid[i]-mid[i-1]-1), "msb r0 0"]
    rows += ["reverse r0 r0", *delay(mid[9]-mid[8]-2), "expect 0 1",
             "send r0 4096", "jump idle", "retry: read r7 cause",
             "high: fork 0 high ready", "ready: recover listen"]
    return "\n".join(rows)


def controller(mode):
    # CPHA 0 changes the first MOSI bit ahead of the leading edge.
    # CPHA 1 changes it on the leading edge. Both sample at T+20.
    idle, phase = divmod(mode,2)
    launch = idle ^ phase
    rows = [f"drive {idle}0", "idle: fork 5 idle get", "get: recv r0 1",
            "load_shift r0", "mark 1", "delay 9"]
    for i in range(8):
        rows += [f"shiftout 7 {launch}0 {launch}1 b{i} b{i}",
                 f"b{i}: read r1 pads", "xori r1 2", "delay 7", "drive r1"]
        if i < 7:
            rows.append("delay 9")
    if not phase:
        rows += ["xori r1 2", "delay 8", "drive r1"]
    rows += ["delay 9", "mark 0", "jump idle"]
    return "\n".join(rows)


def response(baud):
    # C sees B's marker one clock after assertion. UIO4 passes through
    # two synchronizers. Sample the value present on each SPI sample edge.
    rows = ["drive 1z", "idle: fork 4 idle start", "start: delay 20"]
    for i in range(8):
        if i:
            rows.append("delay 19")
        rows.append("msb r0 0")
    rows += ["send r0 4096", "reverse r0 r0", "load_shift r0", "drive 0z"]
    edges = [round(HZ*i/baud) for i in range(11)]
    for i in range(10):
        rows.extend(delay(edges[i+1]-edges[i]-1))
        if i < 8:
            rows.extend([f"shiftout 7 0z 1z b{i} b{i}", f"b{i}:"])
        elif i == 8:
            rows.append("drive 1z")
    rows.append("jump idle")
    return "\n".join(rows)


def write_bus(address, khz):
    # One-byte writes. An ideal slave releases SCL immediately. Each low
    # phase includes the six clocks up to the next SDA update. The high
    # phase includes three clocks to observe the synchronized SCL rise.
    low, high = {100:(260,240), 400:(75,50)}[khz]
    rows = [".trap fault", "drive zz", "idle: fork 5 idle get",
            "get: recv r0 1", "wait 1 1 4096", "wait 0 1 4096", f"delay {low}",
            "expect 1 1", "expect 0 1", "drive z0", f"delay {high}",
            f"li r1 {address*2}", "drive 00", "delay 1"]
    for i,reg in enumerate(("r1","r0")):
        rows += [f"load_shift {reg}", "li r2 8", "delay 2",
                 f"bit{i}: shiftout 7 00 0z out{i} out{i}",
                 f"out{i}: read r3 pads", "xori r3 8", f"delay {low-9}",
                 "drive r3", "wait 1 1 4096", f"bit r3 2 driven{i}",
                 "expect 0 1", f"jump lower{i}", f"driven{i}: delay 2",
                 f"lower{i}: xori r3 8", f"delay {high-8}", "drive r3",
                 "delay 4", f"djnz r2 bit{i}", "drive 0z", f"delay {low-7}",
                 "drive zz", "wait 1 1 4096", f"delay {high//2-4}",
                 "read r7 inputs", "andi r7 1", f"delay {high//2-2}",
                 "drive 0z", "jnz r7 stop"]
    rows += ["stop: delay 4", "drive 00", f"delay {low-7}", "drive z0",
             "wait 1 1 4096", f"delay {high}", "drive zz", f"delay {low}",
             "jnz r7 nack", "addi r5 1", "jump idle",
             "nack: addi r6 1", "jump idle",
             "fault: read r7 cause", "addi r4 1", "recover idle"]
    return "\n".join(rows)


def bridge(mode=0, baud=115200, address=0x52, khz=400):
    if mode not in range(4) or not 8 <= address <= 119:
        raise ValueError("invalid mode or reserved I²C address")
    if not 9600 <= baud <= 1_000_000 or khz not in (100,400):
        raise ValueError("expected 9600…1000000 baud and 100 or 400 kHz")
    return [receive(baud),controller(mode),response(baud),write_bus(address,khz)]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--mode", type=int, default=0)
    cli.add_argument("--baud", type=int, default=115200)
    cli.add_argument("--khz", type=int, default=400)
    cli.add_argument("--address", type=lambda text:int(text,0), default=0x52)
    cli.add_argument("-o", required=True, type=Path)
    args = cli.parse_args()
    args.o.write_bytes(image(bridge(args.mode,args.baud,args.address,args.khz)))
