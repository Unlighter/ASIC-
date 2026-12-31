# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - I2C register-read program generator.

"""Generate a one-shot I²C combined transfer for a Signum station.

SCL is the upper pad. Both lines require external pull-ups. At 50 MHz
each 75-clock data setup interval alone gives 1.5 us of SCL low time.
"""
import argparse
from asm import assemble


def source(address, register, count, forward=False):
    if not (8 <= address <= 0x77 and 0 <= register <= 255 and 1 <= count <= 4):
        raise ValueError("expected unreserved 7-bit target, byte register and 1..4 bytes")

    lines = []
    emit = lines.extend
    # Bus idle, then START. Check released SDA rather than driving a one.
    emit(["drive zz", "wait 1 1 4096", "wait 0 1 4096", "delay 75",
          "expect 1 1", "expect 0 1", "drive z0", "delay 60", "drive 00", "delay 5"])

    def transmit(byte, tag):
        emit([f"li r4 {byte}", "load_shift r4", "li r5 8",
              f"bit{tag}: shiftout 7 00 0z zero{tag} one{tag}",
              f"zero{tag}: delay 75", "drive z0", "wait 1 1 4096", "delay 60",
              "drive 00", f"jump next{tag}",
              f"one{tag}: delay 75", "drive zz", "wait 1 1 4096", "delay 30",
              "expect 0 1", "delay 29", "drive 0z",
              f"next{tag}: delay 5", f"djnz r5 bit{tag}"])
        # Capture a NACK before lowering SCL. Each one reaches a real STOP.
        emit(["drive 0z", "delay 75", "drive zz", "wait 1 1 4096", "delay 30",
              "read r7 inputs", "andi r7 1", "delay 28", "drive 0z", "delay 5",
              f"jz r7 ack{tag}", f"li r7 {tag}", "jump stop", f"ack{tag}:"])

    transmit(address << 1, 1)
    transmit(register, 2)
    # Repeated START without giving up the bus.
    emit(["delay 75", "drive zz", "wait 1 1 4096", "delay 60", "expect 0 1",
          "drive z0", "delay 60", "drive 00", "delay 5"])
    transmit(address << 1 | 1, 3)
    for i in range(count):
        emit(["li r5 8", f"rx{i}: delay 75", "drive zz", "wait 1 1 4096",
              "delay 30", f"msb r{i} 0", "delay 29", "drive 0z", "delay 5",
              f"djnz r5 rx{i}"])
        last = i + 1 == count
        emit(["drive 0z" if last else "drive 00", "delay 75",
              "drive zz" if last else "drive z0", "wait 1 1 4096", "delay 60"])
        if last:
            lines.append("expect 0 1")
        emit(["drive 0z" if last else "drive 00", "delay 5"])

    # r6 is the validity count. Never publish partial input to the next station.
    emit(["stop: drive 00", "delay 75", "drive z0", "wait 1 1 4096", "delay 60",
          "drive zz", "delay 75", "expect 0 1", "expect 1 1", "jnz r7 nack",
          f"li r6 {count}"])
    if forward:
        emit(f"send r{i} 4096" for i in range(count))
    emit(["halt", "nack: alarm 0x41"])
    text = "\n".join(lines) + "\n"
    assemble(text)
    return text


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ["address", "register", "count"]:
        parser.add_argument(name, type=lambda s: int(s, 0))
    parser.add_argument("--forward", action="store_true", help="send valid bytes to the next station")
    args = parser.parse_args()
    try:
        print(source(**vars(args)), end="")
    except ValueError as exc:
        parser.error(str(exc))
