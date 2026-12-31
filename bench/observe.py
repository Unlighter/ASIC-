# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Independent waveform decoders.

"""Read pin edges independently of the station compiler. Also inspect sigrok annotations."""
from itertools import groupby
from rig import check, resolved


def pack(bits):
    return int("".join(map(str, bits)), 2)


def odd(bits):
    check(len(bits) == 11 and bits[0] == 0 and bits[-1] == 1, "serial framing")
    check(sum(bits[1:10]) % 2 == 1, "odd parity")
    return pack(bits[1:9][::-1])


def observe(name, payload, trace):
    a, b, c = payload
    raw = bytes(map(resolved, trace))
    s = [x & 1 for x in raw]
    spans = [(v, sum(1 for _ in g)) for v, g in groupby(s)]
    # Clocks use UIO1, data UIO0, and I²S word select UIO2.
    rises = [i for i in range(1, len(raw)) if (raw[i-1] & 2) < (raw[i] & 2)]
    falls = [i for i in range(1, len(raw)) if (raw[i-1] & 2) > (raw[i] & 2)]
    bits = [s[i] for i in rises]
    if name == "ps2":
        check(len(falls) == 22, "PS/2 clock count")
        check(all(falls[i+1] - falls[i] == 80 for i in range(21) if i != 10), "PS/2 period")
        check(all((w >> 8) & 3 == 0 for w in trace), "driven high on PS/2")
        data = [s[i] for i in falls]
        check([odd(data[:11]), odd(data[11:])] == [a, b], "PS/2 bytes")
        # sigrok 0.5.3 consumes the first edge of the next byte to retire a word.
        return [f"Data: {a:02x}", "Parity OK", "Stop bit"]
    if name == "i2s":
        words = [a*256+c, b*256+(255-c)]
        check(len(rises) == 33 and rises[-1]-rises[0] == 32*8, "I²S clocks")
        check([raw[i] >> 2 & 1 for i in rises] == [0]*16+[1]*16+[0], "I²S WS lead")
        check([pack(bits[1:17]), pack(bits[17:])] == words, "I²S sample data")
        return [f"Left channel: {words[0]:08x}", f"Right channel: {words[1]:08x}"]
    if name == "rgb_led_ws281x":
        high = [n for v,n in spans if v]
        check(len(high) == 24 and set(high) <= {8,16}, "pixel widths")
        check(all(spans[i][1]+spans[i+1][1] == 25 for i in range(1,47,2)), "pixel period")
        check(min(spans[0][1], spans[-1][1]) >= 6000, "reset interval")
        check(pack([n//8-1 for n in high]) == int.from_bytes(payload, "big"), "GRB bits")
        return [f"#{b:02x}{a:02x}{c:02x}", "RESET"]
    if name == "qi":
        # A mandatory transition delimits each cell. A midpoint edge denotes one.
        edges = [i for i in range(1, len(s)) if s[i] != s[i-1]]
        rel = {i-edges[0] for i in edges}
        check(rel.issubset(range(0, 4901, 50)) and rel.issuperset(range(0, 4901, 100)), "Qi edges")
        data = [int(i in rel) for i in range(50, 4900, 100)]
        check(all(data[:16]), "Qi preamble")
        header, value, parity = (odd(data[i:i+11]) for i in (16,27,38))
        check(header == 1 and value == a and header ^ value ^ parity == 0, "Qi packet")
        return [f"Signal Strength: {a}", "Checksum OK"]
    if name == "ir_nec":
        check(spans[1:3] == [(0,1440),(1,720)], "NEC leader")
        check([n for v,n in spans[3:] if not v] == [90]*33, "NEC burst")
        cells = [{90: 0, 270: 1}[n] for v,n in spans[3:-1] if v]
        frame = [pack(cells[i:i+8][::-1]) for i in range(0,len(cells),8)]
        check(frame == [a,255-a,b,255-b], "NEC complements")
        return [f"Address: 0x{a:02X}", f"Command: 0x{b:02X}"]
    if name in ("ir_rc5", "dali"):
        rc5 = name == "ir_rc5"
        start, half, n = (500,160,14) if rc5 else (1000,100,17)
        symbols = s[start:start+2*n*half:half]
        check(len(symbols) == n*2 and all(u!=v for u,v in zip(symbols[::2],symbols[1::2])),
              "missing Manchester transition")
        if rc5:
            msg = symbols[::2]
            check(pack(msg[:2]) == 3 and msg[2] == c%2 and pack(msg[3:8]) == a%32
                  and pack(msg[8:]) == b%64, "RC-5 fields")
            return [f"Address: {a%32} ", f"Command: {b%64} "]
        msg = symbols[1::2]
        check(msg[0] == 1 and pack(msg[1:9]) == (a%64)*2 and pack(msg[9:]) == b, "DALI fields")
        return [f"Short address: {a%64}", f"Arc Power Level: {b}"]
    if name == "dmx512":
        check(spans[1:3] == [(0,400),(1,48)], "DMX break or mark")
        cursor = 508
        slots = []
        for _ in range(4):
            word = s[cursor+8:cursor+176:16]
            check(word[0] == 0 and word[9:] == [1,1], "DMX framing")
            slots.append(pack(word[1:9][::-1]))
            cursor += 192
        check(slots == [0,a,b,c], "DMX slots")
        return ["Break","MAB","Start code"] + [f"{v} / {hex(v)}" for v in slots]
    if name == "cec":
        check(all((w >> 8) & 1 == 0 for w in trace), "driven high on CEC")
        check(spans[1:3] == [(0,370),(1,80)], "CEC leader")
        data = [{60:1,150:0}[n] for v,n in spans[3:] if not v]
        check(len(data) == 40 and data[8::10] == [0,0,0,1] and all(data[9::10]), "CEC EOM or ACK")
        packet = bytes(pack(data[i:i+8]) for i in range(0,40,10))
        check(packet == bytes([79,137,a,b]), "CEC bytes")
        return [packet.hex(":")]
    if name == "mdio":
        check(len(bits) == 64 and all(bits[:32]) and pack(bits[32:36]) == 5, "MDIO head")
        check(pack(bits[36:41]) == 1 and pack(bits[41:46]) == 16 and bits[46:48] == [1,0],
              "MDIO target")
        check(pack(bits[48:]) == a*256+b, "MDIO value")
        return [f"WRITE: {a:02X}{b:02X} PHYAD: 01 REGAD: 16"]
    raise ValueError("unknown wire format")


def annotations(lines, expected):
    for line in lines:
        check(not any(bad in line.lower() for bad in ("error", "invalid", "warning")),
              "decoder diagnostic " + line)
    # Accept a descriptive suffix only on the two RC-5 labels.
    for token in expected:
        check(any(line == token or (token.endswith(" ") and line.startswith(token))
                  for line in lines), f"missing sigrok field {token!r}")
