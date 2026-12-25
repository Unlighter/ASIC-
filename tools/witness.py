"""Compile pin samples into run words, or convert a dump to VCD."""
from itertools import groupby, repeat
import argparse
from pathlib import Path


def encode(samples):
    words = []
    for value, group in groupby(samples):
        if type(value) is not int or not 0 <= value <= 15:
            raise ValueError("expected one four-bit value per clock")
        n = 0
        for _ in group:
            if n == 4096:
                words.append(value << 12 | 4095)
                n = 0
            if len(words) == 64:
                raise ValueError("more than 64 runs")
            n += 1
        words.append(value << 12 | (n-1))
    if not words:
        raise ValueError("empty recording")
    return words


def expand(words):
    if not 1 <= len(words) <= 64:
        raise ValueError("invalid store length")
    for word in words:
        if type(word) is not int or not 0 <= word <= 65535:
            raise ValueError("invalid word")
        yield from repeat(word >> 12, 1 + (word & 4095))


def samples_to_vcd(words, hz=40_000_000):
    if not 1 <= hz <= 40_000_000:
        raise ValueError("clock out of range")
    rows = ["$timescale 1ps $end", "$scope module witness $end",
            "$var wire 4 ! sample [3:0] $end", "$upscope $end", "$enddefinitions $end"]
    last = None
    for i, value in enumerate(expand(words)):
        if value != last:
            rows.extend([f"#{round(i * 1e12 / hz)}", f"b{value:04b} !"])
        last = value
    rows.extend([f"#{round((i+1)*1e12/hz)}", "bxxxx !"])
    return "\n".join(rows) + "\n"


def usb_data(payload, data1=False):
    """Low-speed DATA0/1, D− in bit 0. 24 MHz, 16 samples per bit.
    This is a host encoder for a finite packet, without a receiver or PHY.
    """
    if len(payload) > 8:
        raise ValueError("low-speed data payload must fit eight bytes")
    crc = 0xffff
    for b in payload:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ (0xa001 if crc & 1 else 0)
    data = bytes([0x4b if data1 else 0xc3]) + bytes(payload) + (crc ^ 65535).to_bytes(2, "little")
    yield from usb_symbols(data)


def usb_symbols(data):
    level = 1
    ones = 0
    for b in b"\x80" + data:
        for i in range(8):
            if b >> i & 1:
                ones += 1
            else:
                ones = 0
                level ^= 3
            yield from repeat(level, 16)
            if ones == 6:
                ones = 0
                level ^= 3
                yield from repeat(level, 16)
    yield from repeat(0, 32)
    yield from repeat(1, 16)


def usb_in(address, endpoint):
    """Compile a low-speed IN token. Field order is address, endpoint, CRC5."""
    if not (0 <= address < 128 and 0 <= endpoint < 16):
        raise ValueError("USB address or endpoint out of range")
    bits = address | endpoint << 7
    crc = 31
    for i in range(11):
        feedback = (bits >> i ^ crc) & 1
        crc = crc >> 1 ^ (20 if feedback else 0)
    token = bits | (crc ^ 31) << 11
    yield from usb_symbols(bytes([0x69]) + token.to_bytes(2, "little"))


def usb_reply(payload, data1=False):
    """One idle bit including the boundary. Q2 enables an external driver."""
    yield from repeat(0, 15)
    for symbol in usb_data(payload, data1):
        yield 4 | symbol


def manchester(payload):
    """10 Mbit/s Manchester symbols at 40 MHz, first bit is LSB."""
    for byte in payload:
        for i in range(8):
            a = 1 if byte >> i & 1 else 2
            yield from (a, a, 3-a, 3-a)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("kind", choices=["samples", "usb0", "usb1", "manchester", "dump"])
    p.add_argument("data", help="hex nibbles, payload hex or a whitespace-separated hex word dump")
    p.add_argument("--vcd", type=Path)
    p.add_argument("--hz", type=int)
    args = p.parse_args()
    if args.kind == "dump":
        words = [int(s, 16) for s in args.data.split()]
        list(expand(words))
    elif args.kind == "samples":
        words = encode(int(ch, 16) for ch in args.data if not ch.isspace())
    elif args.kind == "manchester":
        words = encode(manchester(bytes.fromhex(args.data)))
    else:
        words = encode(usb_data(bytes.fromhex(args.data), args.kind == "usb1"))
    print(" ".join(f"{w:04x}" for w in words))
    if args.vcd:
        hz = args.hz or (24_000_000 if args.kind.startswith("usb") else 40_000_000)
        args.vcd.write_text(samples_to_vcd(words, hz))


if __name__ == "__main__":
    main()
