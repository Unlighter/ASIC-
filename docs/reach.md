# Rivet Reach

[Source](../reach/) · [Pin tests and FPGA route](https://github.com/Unlighter/ASIC-/actions/workflows/reach.yml) · [CMOS5L experiment](https://github.com/Unlighter/ASIC-/actions/workflows/reach-tile.yml) · [Release chip](physical.md)

Reach is an alternative build for longer programs and faster links. **The GDS
in the release archive implements the 40 MHz Relay design.** It has no Reach
commands. Both targets start from the same lane, recorder and link sources.
The alternative adds four SRAMs, an eight-register processor and a second
Ethernet datapath. One synthesis target includes the whole extension.

## Change the behavior

| Example | Source of the decision | Pin observation |
|---|---|---|
| [Channel calibration](../reach/dispatch.py) | A 256-entry calibration table becomes 775 instructions | Correct triples on UART trigger SPI writes with a channel-dependent offset |
| [Odd requests](../reach/filter.rr) | One 16-bit field, filtered by type, mask, verified FCS and program | The reply MAC address, field, tag and FCS change with the request |
| [Even requests](../reach/even.rpy) | Reprogram the decision over SPI and retain the template | The same valid odd request now gets silence |
| [HID endpoint](../reach/report.rpy) | Firmware computes a byte from live pins | A retry preserves the old byte until an ACK, then new data can appear |

Run from the repository root. Python 3.11 works without third-party packages
for compilation. The hex files contain one 32-bit SPI transaction per line,
in wire order, including CRC-8. The binary files contain big-endian instructions.

```sh
mkdir -p build
python3 reach/dispatch.py reach/calibration.json >build/cal.rr
python3 reach/assemble.py build/cal.rr --binary build/cal.bin >build/cal.hex
python3 reach/language.py reach/even.rpy --policy >build/even.rr
python3 reach/assemble.py build/even.rr --options 2 --binary build/even.bin >build/even.hex
python3 reach/language.py reach/report.rpy >build/report.rr
python3 reach/assemble.py build/report.rr --options 5 --binary build/report.bin >build/report.hex
```

### Why four banks?

A calibration record is three UART bytes, channel, reading and their XOR.
Only a correct check byte reaches the lookup. Eight bit tests select one of
256 corrections. The result wraps to a byte. Every channel takes the same
number of decisions. The instruction memory holds the whole binary tree
while both lanes keep their program banks. Changing a correction requires
rebuilding and reloading the image. A full replacement pauses Reach.

[The test](../reach/ports.py) visits the channels in a permutation with
stride 73. A second process observes chip select, clock and data and
checks the SPI stream after every record, including four damaged triples.
The UART uses 347 clocks per bit at 40 MHz. The SPI writer leaves its
receive queue empty. The SPI host stays idle throughout the records.

### Execution and I/O

Reach has **one 1,024 × 32 instruction space**, eight byte registers,
a 16-bit timer and four programmable output bits. Two independent 32-word
lane programs retain their own spare banks. The old Relay and Reach cannot
master the lane queues together. Reach can run beside one selected link.
USB and Ethernet share digital pins. A link or a recording can hide
the processor outputs from the package.

The low word implements the [Relay instructions](relay.md#instruction-reference).
Bits 25–16 hold an absolute branch destination. The low six target bits
are redundant. Ordinary words have bits 31–26 clear. Extension 1
publishes register d and extension 2 approves a pending frame if d is
nonzero. Other extensions fault. PC wraps after 1023. Falling past a shorter
image faults on the unloaded address. Both halt and fault clear the four
outputs and retain inspection state until stop. A blocked queue instruction
stays in execute. On an accepted SPI command the host has priority.

The [structured language](../reach/language.py) adds fieldhi(), fieldlo(),
events(), publish(x) and approve(x). Events bit 0 is the pending request
and bit 1 is USB configured. Assembly spells these reads as
`read r0 events`, for example. Register arithmetic wraps at eight bits.
The synchronous memory version needs two clocks for an unstalled
instruction. The ECP5 version registers fetched words and needs three.
A delay operand counts from the two-clock implementation and costs one
extra clock on ECP5. The browser Relay editor targets the smaller chip.

All command numbers below are hexadecimal. Use the base SPI framing
and clock out the response in the following transaction.

| Opcode | Operation |
|---|---|
| 40 | Clear the stopped loader, including an incomplete pair |
| 41, 42 | Buffer low half, then commit high half and advance the length |
| 43 | Start at an uploaded word, with no half pending |
| 44 | Stop and clear registers, pads, publication and run state |
| 45 | Read active, halt, fault, half, execute, blocked in bits 15…10, then PC |
| 46 | Read committed length, 0…1024 |
| 47 | Set options while stopped with the shared link disabled |
| 48 | Read publication in bits 15…8 and register indexed by data bits 2…0 |

Options bit 0 selects full-speed USB, bit 1 selects RMII-style Ethernet
and bit 2 takes the HID report from the publication register. Select the
link separately with the [existing commands](links.md). Stop and clear do
not release an enabled link. Explicitly release it before changing options.
An accepted write returns 5A followed by the opcode. E040 indicates an
invalid loader operation. Test the response to every write before launch.

## Digital links

Use a fixed clock and a separate reset for each rate. The clocks below
are simulation targets. See the [electrical limits](links.md) before
using external fixtures. Neither port supplies an analog PHY.

* **48 MHz USB** uses four samples per 12 Mbit/s bit, with full-speed
  J polarity on the existing D− and D+ pins. At 24 MHz low speed still
  uses 16 samples. Hardware handles NRZI, stuffing, CRC, descriptors,
  address, configuration, endpoint state and retry. Firmware controls
  report content. The test enumerates at address 63, includes a lost
  status ACK, rejects malformed requests and moves a transition by one
  clock in each direction. The HID personality and packet format are
  fixed. This is a digital peer test without USB compliance measurements.
* **50 MHz Ethernet** accepts two bits per clock on UI3 and UI4, least
  significant bit first. UI5 must mark the exact frame from preamble through
  FCS and UI6 marks errors. Provide a clean synchronous valid signal.
  Raw PHY CRS_DV may require an external adapter. UO1 and UO2 carry TX,
  UO3 enables it and UO4 indicates pending. The parser expects seven 55
  bytes, D5 and 60…1514 bytes followed by a four-byte FCS. It checks a
  programmed EtherType and masked two-byte field entirely before FCS.
  Only a complete accepted frame opens a 48-clock decision window.
  A new carrier cancels a pending decision. There is one outstanding
  request and no receive buffering for full duplex.
* The transmitter uses a 60…128 byte even-length template. It replaces
  destination bytes 0…5 with the sender, bytes 14 and 15 with the received
  field and byte 16 with the published tag at approval. It generates a new
  FCS. A late decision goes unanswered. Keep the host idle while processing
  frames. A host command at the approval edge suppresses the grant.

### A deadline the compiler can check

A bounded policy reads only the selected field, computes a tag and
finishes with one approval. The compiler checks the actual encoded words
for a fixed polling loop, straight-line body and drain loop. It rejects
queue waits, data-dependent branches and oversized decisions. The even
rule has nine body instructions. An event that just missed the read needs
at most three instruction periods to reach another read, two for the mask
and branch, then nine for the decision. That is **28 clocks** on SRAM
and **42 clocks** on the registered build. The default compiler checks the
slower pipeline. This bound assumes the processor is already polling,
the field stays stable and the host stays idle.

[The decision proof](../reach/certificate.py) loads the compiled words
into synchronous ROM and checks the actual processor at its final execute
edge, from the fetch of a successful poll. With free initial registers
and an arbitrary stable 16-bit field, it must publish high XOR low and
approve precisely the even fields. The proof runs on both pipelines.
Inverting the immediate low bit must produce a counterexample. It assumes
a valid image and an uninterrupted pending event. The polling delay is
accounted for separately. This proof excludes the physical SRAM and PHY.

## Reproduce the checks

Use Icarus, Verilator and the [test requirements](../test/requirements.txt).
The proof job pins Yosys 0.52 and Lean 4.19.0. The FPGA job pins OSS CAD
Suite and seed 17. Build targets share generated directories, so run them
sequentially in a checkout.

```sh
make reach             # inferred memory
make reach-ihp         # hash-checked IHP functional memory models
make reach-fpga-test   # registered instruction timing
make reach-proof       # SAT, negative controls and four Lean gate properties
make reach-fpga        # placement and routing, ECP5-25K CABGA381
python3 reach/tile.py  # isolated Tiny Tapeout files in build/tile
```

The [gate extraction](../formal/extract.py) checks the reflected CRC
dibit order, frame predicate, transmit launch and USB timer in Lean.
The [inductive checks](../reach/prove.py) cover execution and loading
with arbitrary SRAM outputs and the request/approval state machine.
Deliberate overread, truncated target, FCS inversion and approval bypass
edits must fail. The [processor trace theorem](../formal/Processor.lean)
applies to Relay only.

The [ECP5 run](https://github.com/Unlighter/ASIC-/actions/runs/52064578758)
reported 60.47 MHz after routing at a 50 MHz target, four DP16KD blocks,
5,999 combinational elements and 1,582 flip-flops. This is an unconstrained
pin placement estimate. No board measurement or bitstream is implied.
The [SRAM integration guide](https://kdp1965.github.io/ihp-um-janestreet-prism/ihp_sram_macro.html)
explains IHP macro packaging. The experiment uses Metal4 straps and requests full
KLayout DRC in place of Magic abstract overlap checks for the SRAMs.

**Physical status.** The [separate 50 MHz attempt](https://github.com/Unlighter/ASIC-/actions/runs/52064578771)
reached detailed routing. The earlier OpenROAD connectivity checks
reported PSM-0069 on both VPWR and VGND. After six hours the runner
stopped during iteration 52 of a routing pass. The last progress line
reported 380 violations. No final DRC, precheck, gate replay or timing
signoff is available for Reach. The SRAM power grid needs to be checked
with the full macro geometry before further routing. Use the
[40 MHz Relay layout](physical.md) for physical evaluation.

## Controller diagnostic

On an idle Reach fixture generate a diagnostic image and copy it to the
external MicroPython controller with [loader.py](../reach/loader.py)
and [host.py](../tools/host.py). This test replaces the program. Start
from reset and leave all link and lane functions off.

```sh
python3 reach/sweep.py >build/sweep.rr
python3 reach/assemble.py build/sweep.rr --binary build/sweep.bin >build/sweep.hex
```

Use the [board guide](bench.md) to initialize the SPI port. Run the
following on the controller. A successful run reports 256 entry points
including the last address wrap. Each test stops and verifies the
register and publication against an independent expectation.

```python
from loader import qualify
rows = qualify(port, open("sweep.bin", "rb").read())
print(len(rows), rows[0], rows[-1])
```

The cocotb controller test drives this same loader through simulated SPI.
Physical sensor, board and link measurements remain open.
