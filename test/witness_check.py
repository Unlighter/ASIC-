"""Independent decoding and negative cases for the waveform compiler."""
import random
from host import Witness
from witness import encode, expand, manchester, samples_to_vcd, usb_data, usb_in, usb_reply


def refused(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError(args)


def unstuff(samples):
    cells = [samples[i:i+16] for i in range(0, len(samples), 16)]
    assert all(len(cell) == 16 and len(set(cell)) == 1 for cell in cells)
    line = [cell[0] for cell in cells]
    assert line[-3:] == [0, 0, 1]
    raw = [int(a == b) for a, b in zip([1]+line, line[:-3])]
    bits, ones = [], 0
    for value in raw:
        if ones == 6:
            assert not value
            ones = 0
            continue
        bits.append(value)
        ones = ones+1 if value else 0
    assert ones != 6 and not len(bits) % 8
    return bits


def recover_usb(samples):
    bits = unstuff(samples)
    frame = bytes(sum(bits[i+j] << j for j in range(8)) for i in range(0, len(bits), 8))
    assert frame[0] == 128 and frame[1] in (0xc3, 0x4b)
    # MSB-first register with mirrored serial order. Check the residue
    # over both data and transmitted CRC, independent of packet generation.
    reg = 65535
    for value in bits[16:]:
        carry = (reg >> 15) ^ value
        reg = ((reg << 1) & 65535) ^ (0x8005 if carry else 0)
    assert reg == 0x800d
    return frame[1], frame[2:-2]


def checks():
    rng = random.Random(20270118)
    for n in (1, 2, 4095, 4096, 4097, 64*4096):
        data = [7]*n
        assert list(expand(encode(data))) == data
    refused(encode, [0]*262145)
    refused(encode, [0, 1]*33)
    refused(encode, [])
    refused(encode, [16])
    refused(encode, usb_data(bytes(9)))
    refused(encode, usb_data(bytes(8)))
    for _ in range(500):
        data = [rng.randrange(16) for i in range(rng.randrange(1,65))]
        assert list(expand(encode(data))) == data
    for payload in (b"", b"\xff"*8, *[bytes([i]) for i in range(256)]):
        for toggle in (0, 1):
            wire = list(expand(encode(usb_data(payload, toggle))))
            assert recover_usb(wire) == ((0x4b if toggle else 0xc3), payload)
    for address in range(128):
        for endpoint in range(16):
            samples = list(expand(encode(usb_in(address, endpoint))))
            bits = unstuff(samples)
            assert len(bits) == 32
            assert bits[:16] == [0]*7+[1,1,0,0,1,0,1,1,0]
            assert sum(b << i for i,b in enumerate(bits[16:27])) == address + 128*endpoint
            crc = 31
            for bit in bits[16:]:
                crc = ((crc << 1) & 31) ^ (5 if bit ^ (crc >> 4) else 0)
            assert crc == 12
    response = list(usb_reply(b"\xa5"))
    assert response[:15] == [0]*15 and all(v & 4 for v in response[15:])
    assert recover_usb([v & 3 for v in response[15:]]) == (0xc3, b"\xa5")
    refused(encode, usb_in(128, 0))
    refused(encode, usb_in(1, 16))
    for byte in range(256):
        wire = list(expand(encode(manchester(bytes([byte])))))
        assert len(wire) == 32
        assert all(wire[i] != wire[i+2] and wire[i:i+4:2] == [wire[i+1], wire[i+3]]
                   for i in range(0, 32, 4))
        assert sum((wire[4*i] == 1) << i for i in range(8)) == byte
    assert '#75000\nbxxxx !' in samples_to_vcd(encode([2, 3, 3]))
    print("500 run traces, 2048 IN tokens, 516 USB data packets and 256 Manchester bytes round-trip")


class Transcript:
    def __init__(self):
        self.pending = 0
        self.commands = []

    def exchange(self, op, data=0):
        out = self.pending
        if op:
            self.commands.append((op, data))
            self.pending = {32:0x5a20, 34:0x5a22, 35:0x5a23, 36:0x5a24,
                            38:1, 39:0x276, 40:2, 41:0x5a29, 42:3,
                            33:1, 37:0x3001}[op]
        return out


if __name__ == "__main__":
    checks()
    port = Transcript()
    w = Witness(port)
    w.clear()
    w.capture()
    assert w.read() == [0x3001]
    w.append([0xc002])
    w.match(1, 0xd, True)
    assert port.commands[-1] == (36, 0xd081)
    assert w.mismatch() == (2, 2, 7, 6)
    assert w.passes() == 3
    w.stop()
    w.play()
    refused(w.match, 0)
    refused(w.append, [1]*64)
