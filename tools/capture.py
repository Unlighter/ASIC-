"""Cut annotated windows from a passing pin simulation, preserving every edge."""
from pathlib import Path
from xml.etree.ElementTree import parse
import json
import re

tests = list(parse("build/observe.xml").iter("testcase"))
assert len(tests) == 9 and not any(list(t) for t in tests)
parts = re.split(r"(?:reset\n)+", Path("build/pins.txt").read_text())
# The UART test performs an additional reset for its final negative control.
runs = [[int(word, 16) for word in part.split()] for part in parts if part.strip()]
assert len(runs) == 10
captures = []


def highs(data, bit):
    levels = [0] + [value >> bit & 1 for value in data] + [0]
    rising = [i for i, (a, b) in enumerate(zip(levels, levels[1:])) if a < b]
    falling = [i for i, (a, b) in enumerate(zip(levels, levels[1:])) if a > b]
    return [(a, b-a) for a, b in zip(rising, falling)]


def window(test, first, length, title, note, signals, a, b):
    data = runs[test + (test >= 3)][first:first+length]
    assert first >= 0 and len(data) == length and 0 <= a < b < length
    lines = []
    for label, bit in signals.items():
        values = [v >> bit & 1 for v in data]
        edges = [i for i in range(1, length) if values[i] != values[i-1]]
        lines.append([label, values[0], edges])
    captures.append(dict(title=title, note=note, lines=lines, samples=length,
                         source=tests[test].attrib["name"], a=a, b=b,
                         period=41666 if test == 6 else 25000))


# Input bytes at 39:32 and 31:24. Output bytes at 23:16, 15:8 and 7:0.
i2c = {"SDA": 35, "SCL": 36, "A SDA OE": 0, "B SDA OE": 4, "Gate": 39, "Reply": 20}
start, length = highs(runs[6], 39)[-1]
reply, width = highs(runs[6], 20)[-1]
assert length == 2200 and width == 8 and reply-start == 2203
window(5, start-8, 2232, "I²C · complete exchange",
       "A writes 36 hex to address 50 hex. The target pulls SDA down twice for ACK. The gate encloses exactly 2,200 input samples.",
       i2c, 8, 2208)
window(5, reply-24, 52, "I²C · reply timing",
       "The falling gate travels through the two input registers. The marker that follows lasts eight clocks, or 200 ns.",
       i2c, 24, 32)
usb = {"RX D−": 35, "RX D+": 36, "TX D−": 17, "TX D+": 18, "Drive": 19, "Configured": 20}
responses = highs(runs[7], 19)
assert len(responses) == 40 and responses[0][1] == 304
window(6, responses[0][0]-140, 510, "USB · first ACK",
       "The host finishes a SETUP data packet. Drive brackets the device ACK, including SYNC, PID and end of packet.",
       usb, 140, 444)
begin, end = responses[32][0], responses[33][0]
assert responses[32][1] == responses[33][1] == 720
assert all(((runs[7][begin+i] ^ runs[7][end+i]) & 14 << 16) == 0 for i in range(720))
window(6, begin-40, end-begin+800, "USB · lost interrupt ACK",
       "The host changes the input report before retrying. The two device packets retain the same data and toggle. Cursors mark both starts.",
       {**usb, "Report 0": 24}, 40, end-begin+40)
ether = {"RX": 35, "Carrier": 36, "TX": 17, "Enable": 18, "Queued": 19, "Match": 20}
frames, sent = highs(runs[8], 36), highs(runs[8], 18)
assert len(frames) == 6 and len(sent) == 2 and sent[0][1] == 2304
start, length = frames[4]
gap = sent[0][0] - start - length
assert 384 <= gap < 396
window(7, start-20, length+gap+2344, "Ethernet · frame turnaround",
       "The 64-byte MAC frame passes both filters and the FCS check. Measure from external carrier fall to TX enable, including sampling latency.",
       ether, 20+length, 20+length+gap)
window(7, sent[0][0]-16, 312, "Ethernet · Manchester TX",
       "The transmitter emits seven preamble bytes, the D5 delimiter and the beginning of the destination address. A bit spans four samples.",
       ether, 16, 20)
window(7, frames[2][0]+2240, 560, "Ethernet · corrupt FCS",
       "The last Manchester bit is inverted. Coding remains legal but the FCS fails. No reply is queued during the quiet interval.",
       ether, 64, 448)
first = highs(runs[0], 23)[0][0]
window(0, first-350, 710, "SPI host · bad length",
       "A short frame sets the host error flag. The subsequent read clocks out the error response and clears the flag.",
       {"CS_n": 34, "SCK": 33, "MOSI": 32, "MISO": 16, "Bad frame": 23}, 350, 681)
first = highs(runs[1], 4)[1][0]
window(1, first-35, 90, "Bank exchange · one-clock release",
       "Lane B releases its pad on the swap edge. Lane A continues its ten-clock waveform during the exchange.",
       {"A0": 8, "A1": 9, "A0 OE": 0, "B0": 12, "B0 OE": 4}, 34, 35)
first = highs(runs[2], 8)[0]
window(2, sum(first)-50, 2350, "UART · physical jumper model",
       "The ideal jumper copies A0 to B0. The receiver queues the byte after a valid stop. This simulation uses 217 clocks per bit.",
       {"A0": 8, "B0 input": 28, "B ready": 20, "B fault": 22}, 50, 267)
first = highs(runs[4], 20)[0][0]
window(3, first-20, 58, "Witness · rearm",
       "Two matching requests, two replies. The low separator rearms the matcher.",
       {"Gate": 39, "D0": 35, "D1": 36, "Q0": 17, "Q1": 18, "Q3": 20}, 20, 43)
first = highs(runs[5], 39)[-1][0]
window(4, first-10, 90, "Witness · overflow",
       "The input alternates for 65 samples. Only 64 rows are available. The test reads the overflow fault through SPI afterwards.",
       {"Gate": 39, "D0": 35, "D1": 36, "D2": 37, "D3": 38}, 10, 75)
# Use B1 (SCK) rather than the controller's idle chip select as the
# anchor. The host clock must stay quiet across the accepted packets.
bridge = runs[9]
edges = highs(bridge, 13)
assert len(edges) == 16
first = edges[0][0]
last = edges[8][0]
start = highs(bridge, 24)[0][1] - 4
assert not any(v & (1 << 33) for v in bridge[start:last+250])
signals = {"UART A0": 24, "SPI CS": 15, "SCK": 13, "MOSI": 12,
           "Count 0": 17, "Count 1": 18, "Host SCK": 33}
window(8, start, last-start+250, "Relay · silent host",
       "Three UART records arrive. Only the first and third pass their checksum. B emits two SPI frames without a host clock.",
       signals, first-start, last-start)
window(8, first-60, 300, "Relay · first SPI byte",
       "The router adds 31 and 12 hex. Sample MOSI on each rising edge of SCK to read 43 hex, MSB first.",
       signals, 60, edges[7][0]-first+60)
assert {t["source"] for t in captures} == {t.attrib["name"] for t in tests}
out = json.dumps(captures, separators=(",", ":"), ensure_ascii=False)
Path("build/captures.js").write_text("const captures = " + out + ";\n")
print(len(captures), "windows from", len(tests), "RTL tests")
