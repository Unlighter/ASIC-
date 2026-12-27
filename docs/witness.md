# Witness hardware and experiments

A recorded transaction can become a test without being identified as a
particular protocol. The host can read the capture, play it on another
port, or append a response and leave the chip to check future requests.
No lane instructions run on behalf of the recorder. Both lanes remain
available throughout the test.

## Three passes over one bus

The [fixture regression](../test/test.py) joins A0 to B0 (SDA), A1 to
B1 (SCL), then resolves the line levels with ideal pull-ups. A runs
[i2c_write](../firmware/i2c_write.rv), B runs
[i2c_target](../firmware/i2c_target.rv). Both programs use open drain.
The host arms B first by pushing A0 hex, the write address byte for
target 0x50. It pushes the same address to A. A sends the literal 0x36
from PC 15. B must acknowledge twice and see STOP before publishing.
A returns both ACK levels in bits 1 and 0 of one byte.

1. **Transfer.** The host expects 0100 and 0136 hex from the respective
   queues. The high byte identifies image 1. A NACK is visible to the
   controller, which still finishes the fixed transaction.
2. **Record.** Repeat the transfer with SDA and SCL also wired to UI3 and
   UI4. The fixture raises UI7 at START for exactly 2,200 clocks and holds
   UI5 and UI6 low. At 40 MHz this captures 55 µs, including idle after
   STOP. The host reads all [52 rows](../examples/i2c.hex) over SPI.
   The test checks them against the bus at every clock and independently
   reads the rising edges as 10100000, ACK, 00110110, ACK and the low
   SDA preceding STOP.
3. **Recognize.** Append 8007 hex and arm a comparison of the first 52
   rows with mask 3. Repeat exactly. Only after the end of the window
   does the marker appear on UO4 for eight clocks. Check that both RX
   queues still deliver their bytes and the pass count increases by one.

Select **I²C · RTL capture** in [the offline bench](../lab/Rivet.html)
to reproduce pass three. Move the boundary a clock late. The marker
disappears, even though none of the earlier data or ACKs changed.

The demonstration uses a synchronous fixture. On a board use an
external window generator or FPGA with the same timebase. Include any
trailing idle samples when repeating a recording. Propagation delay and
analog rise time can change the sampled waveform. A normal I²C transfer
can be legal and still fail this exact comparison.

## On the wire

UI7 is the gate. UI6–3 correspond to D3–0. All five inputs pass through
two registers. For playback and checks UO4–1 correspond to Q3–0. The
outputs drive zero outside the active reply, including after a fault.
These are dedicated outputs. Provide external gating for a shared bus.
When Witness releases ownership the same pins show lane status again.
The two lane fault signals and host MISO stay available.

Each row stores one unchanged four-bit value and a duration. Bits
15–12 are the level and 11–0 store the number of clocks minus one.
A run can span 1–4,096 clocks. The 64 rows therefore cover between
1.6 µs of continuous transitions and 6.5536 ms at a constant level at
40 MHz. A longer constant run splits into adjacent rows. The RAM has
one write port. The currently growing run remains outside it until a
transition, a full row or the falling gate sample.

Use the [host frame format](architecture.md#host-wire-format) with
the following **whole command bytes**. Responses arrive one frame
later. Numbers in the command table are hexadecimal.

| Byte | Argument and effect | Response |
|---|---|---|
| 20 | Clear, discard recording, restore status outputs | 5A20 |
| 21 | Append one row when idle | Previous size or E021 |
| 22 | Arm capture, discard previous contents, restore status outputs | 5A22 or E022 |
| 23 | Play the entire store on a rising gate, bit 7 for repeat | 5A23 or E023 |
| 24 | Check prefix, then play suffix. Mask 15–12, repeat 7, prefix row count 6–0 | 5A24 or E024 |
| 25 | Read one stored row by zero-based index when idle | Data or E025 |
| 26 | Status | Owns 15, phase 14–12, fault 11–9, mode 8–7, size 6–0 |
| 27 | Failure position | Row 13–8, expected 7–4, observed 3–0 |
| 28 | Offset | Zero-based clock in current row 11–0 |
| 29 | Stop without changing output ownership. Discard an unfinished capture | 5A29 |
| 2A | Completed plays or matches since last arm | Count modulo 65,536 |

The prefix must have 1–64 rows, fit in the current store and use a
nonzero mask. An empty suffix counts matches without emitting a pulse.
Because any row can equal E025, use the idle and size information before
reading. Keep one host in charge during uploads and reads.

| Phase | Meaning |
|---|---|
| 0 | Idle. Read status before editing the store |
| 1, 2 | Wait for a low sample, then a high sample |
| 3 | Record while gate remains high |
| 4 | Check remaining input samples |
| 5 | Require low on the very next clock |
| 6 | Play one sample each clock |
| 7 | Clear outputs and credit one completion |

Modes 0, 1 and 2 are record, play and compare. In compare mode the
first high sample is clock zero. For an N-clock match, the gate must
be low at clock N. The first registered reply appears immediately
after edge N+1. Add two cycles for the input synchronizer when measuring
from the pads. In pure play mode the first output follows the first high
by one internal clock. Repeat waits for another low after completion.
Triggers during playback are ignored. An armed unit may wait indefinitely.
Send STOP or CLEAR to cancel.

| Fault | Result |
|---|---|
| 1 | The capture needed a 65th row. Appending and playback are inhibited. Clear it or start a new capture |
| 2 | First mismatch on a selected pin. Read row, offset, expected and observed |
| 3 | The gate ended early. Row and offset identify the missing sample |
| 4 | Gate high at the boundary. The index stays on the last prefix row and age is zero |

A failure disarms repeat. For fault 4 use the total programmed length
as the fault clock. The expected nibble is meaningful for faults 2 and 3.

## Host and training example

With the port from the [board guide](bench.md), these calls reproduce
the default four-wire bench. Keep UI7 low while arming.

```python
from host import Witness
w = Witness(port)
w.clear()
w.append([0x3001, 0x4000, 0x7003, 0, 0xc002, 0xb000, 0x5001])
w.match(4, mask=15, repeat=True)
# Apply the window externally, then inspect the result.
print(w.status(), w.passes())
if w.status()["fault"] == 2:
    print(w.mismatch())
w.clear()
```

To learn from hardware captures, call `w.capture()`, apply a complete
window and call `w.read()` after status returns to idle. Store each
capture as a line of four-digit hex words as in
[fixture.json](../examples/fixture.json). The host rejects overflow.
On a workstation run the following commands.

```sh
python3 tools/learn.py examples/fixture.json
python3 tools/witness.py dump "$(cat examples/i2c.hex)" --vcd i2c.vcd
python3 tools/witness.py usb0 a5 --vcd packet.vcd
python3 tools/witness.py manchester 55d5 --vcd symbols.vcd
```

The learner keeps exactly the pins that agree on every accepted
trace at every sample. Every usable mask is a subset of this mask.
A negative that still matches it rules out **every** fixed mask.
The compiler reports the first failing clock of each separated negative
and merges adjacent projected levels before allocating rows. It cannot
accept different positive gate lengths or learn phase shifts. In the
example D3 varies, leaving mask 7. The three failures occur at clocks
5, 7 and 8. For jitter on a single line use the pulse teacher instead.

## Boundaries of the line-code experiments

The next two examples exercise stored waveforms. For live packet
handling, use the separate [hardware link modes](links.md).

**USB low speed.** At 24 MHz, 16 clocks represent one bit. The host
constructs the sync, PID, CRC, bit stuffing, NRZI and end of packet.
In the IN experiment the stored request is address 5, endpoint 1.
The first synchronized gate sample must coincide with the first K.
The window includes the final J after two SE0 bit times. The boundary
and 15 more clocks with Q2 low give one bit of idle.
Q2 then enables the fixture driver while Q0 and Q1 encode D− and D+.
The response is DATA0 containing A5 hex. The compare mask is 3.
The chip rejects any altered selected sample, including a corrupt CRC
waveform. It does not compute a new CRC on incoming traffic. The two
bursts take 54 rows together. Long packets can exceed capacity even
within the eight-byte endpoint limit. There is no clock recovery,
enumeration or automatic toggle management. Use digital test equipment
or an appropriate transceiver. Never attach these logic pins directly to USB.

**Manchester.** At 40 MHz a payload bit spans four clocks, two per
half-symbol. Bits 0 and 1 are complementary. The generator sends
least-significant bit first. This checks 10 Mbit/s symbol timing only.
No Ethernet PHY, frame checking, collision handling or MAC is implied.

## Additional clock-aligned presets

The final two [bench presets](links.md#two-clock-aligned-exchanges)
exercise a full-speed USB token and a 100 Mbit/s RMII exchange with
external framing. Both use the same comparison logic. Each preset
rebuilds the packet and checksum when you change the reply byte.
Changing the payload can change how many rows fit.
