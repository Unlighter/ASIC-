"""Build deterministic fixtures shared by the standalone lab and RTL tests."""
from pathlib import Path
import burst
from itertools import repeat
import json
from witness import encode, expand, manchester, usb_data, usb_in, usb_reply


def uart(byte):
    for bit in [0, *[(byte >> i) & 1 for i in range(8)], 1]:
        yield from repeat(bit, 40)


def spi(byte):
    # Bits 2:0 are CS_n, SCK, MOSI. Mode 0, MSB first, 5 MHz.
    yield 4
    for i in reversed(range(8)):
        bit = (byte >> i) & 1
        yield from repeat(bit, 4)
        yield from repeat(2 | bit, 4)
    yield 0
    yield 4


def led(byte):
    for i in reversed(range(8)):
        high = 32 if (byte >> i) & 1 else 16
        yield from repeat(1, high)
        yield from repeat(0, 50 - high)


def scenes():
    yield "Four-bit exchange", 40, 15, [3,3,4,7,7,7,7,0], [12,12,12,11,5,5], (
        "The pin-level regression uses this exact request. Change clock 5 from 7 to 6.")
    capture = Path("examples/i2c.hex").read_text()
    words = [int(w, 16) for w in capture.split()]
    yield "I²C · RTL capture", 40, 3, expand(words), [8]*8, (
        "Controller and target share SDA and SCL. This capture comes from a real RTL run. The marker lasts 200 ns.")
    yield "UART · 1 Mbaud", 40, 1, uart(0xa6), uart(6), (
        "8N1 on bit 0. The window covers one complete character, including the stop bit.")
    yield "SPI · mode 0", 40, 7, spi(0x9f), spi(0x61), (
        "CS, clock and data on bits 2, 1 and 0. Two consecutive controller traces, no MISO.")
    yield "LED · 800 kbit/s", 40, 1, led(0x53), led(0xd2), (
        "Eight pulse-width symbols per burst. A strip would need more bytes and a latch gap.")
    yield "USB LS · IN → DATA0", 24, 3, usb_in(5, 1), usb_reply(b'\xa5'), (
        "IN to address 5, endpoint 1. Q2 enables a digital DATA0 reply. Requires external clock and packet alignment.")
    yield "USB LS · DATA0", 24, 3, usb_data(b'\xff'), [8]*24, (
        "24 MHz only. Bits 0 and 1 are D− and D+. Output 8 marks an exact packet match.")
    yield "Manchester · 10 Mbit/s", 40, 3, manchester(b'\x55\xd5'), manchester(b'\x31'), (
        "Complementary bits 0 and 1 switch every half-symbol of repeated zeros or ones. Payload only.")


    yield "USB FS · 12 Mbit/s", 36, 3, *burst.usb(), (
        "IN to address 63, endpoint 1. Edit the DATA0 byte to recalculate stuffing and CRC16. Aligned digital samples with an external packet gate.")
    yield "RMII · 100 Mbit/s", 50, 3, *burst.rmii(), (
        "Exact Ethernet exchange with a synchronous RX gate. Change the first reply payload byte to recalculate FCS. Experimental 50 MHz clock, above the 40 MHz design target.")


if __name__ == '__main__':
    presets = []
    for name, clock, mask, request, reply, note in scenes():
        req, res = encode(request), encode(reply)
        assert len(req) + len(res) <= 64
        presets.append(dict(name=name, clock=clock, mask=mask, request=req, reply=res, note=note))
    text = "const presets = " + json.dumps(presets, ensure_ascii=False) + ";\n"
    Path('lab/presets.js').write_text(text)
