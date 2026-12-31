# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Host commands for loading, delegating and launching stations.

"""Emit (command, data) writes. Pass a tools.host.Port to apply on hardware."""


def load(engine, program, peer=False):
    if engine not in range(4):
        raise ValueError("engine must be 0..3")
    base = engine << 4
    yield base + 1, 0
    yield base + 4, program.vector << 8 | program.entry
    if peer:
        yield base + 11, len(program.words)
    else:
        for word in program.words:
            yield base + 2, word & 65535
            yield base + 3, word >> 16


def apply(port, writes):
    for command, value in writes:
        port.exchange(command, value)
        reply = port.exchange(0x43)
        if reply != 0x5a00 | command:
            raise OSError("write rejected", command, reply)


if __name__ == "__main__":
    import argparse
    from pathlib import Path
    from asm import assemble
    from host import packet
    cli = argparse.ArgumentParser(description="Make a binary SPI stream, one CS pulse per four bytes")
    cli.add_argument("images", type=Path, nargs="+")
    cli.add_argument("-o", required=True, type=Path)
    args = cli.parse_args()
    frames = bytearray()
    for n, path in enumerate(args.images):
        for op, value in load(n, assemble(path.read_text())):
            frames.extend(packet(op, value))
    frames.extend(packet(0x40, (1 << len(args.images)) - 1))
    args.o.write_bytes(frames)
