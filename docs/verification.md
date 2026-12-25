# Verification record

## What a passing run establishes

| Layer | Reproduce | Evidence and scope |
|---|---|---|
| Top RTL | `make rtl` | cocotb programs through the external SPI pins. Checks reset, frame length and CRC errors, partial upload, OD mask, result epoch, overflow prevention, fault isolation and live exchange |
| Lane | `make vectors` | Icarus compares 80 bits of state after each of 343,103 clocks against an independent Python stepper. Includes all opcode classes, 22 images and seeded command traffic |
| Temporal checks | `make timing` | OCaml reads binary words and follows branch paths for all 256 byte values on 13 fixed schedules. It rejects an off-by-one budget and an input-dependent program |
| Browser | `node test/lab.js` after vectors | 35,937 three-run inputs, exact response duration and start, matching Python image. `make bench` also opens the single-file export in headless Chrome |
| RTL safety | `make formal` | ABC PDR checks the actual lane with arbitrary command, pin and program values following initial reset |
| Lean | `make proof` | Assembled pulse and UART words, interval and sequence semantics, queue arithmetic, shift round-trip, bank selection, watchdog arithmetic and pin rules |
| Serial reference | [UART oracle](../.github/workflows/parrot.yml) | A Parrot VM program emits every 8N1 string. Python compares the full line value and OE for each of the 217 clocks per symbol |
| FPGA | `make fpga` | Place and route the wrapper on an iCE40 HX8K CT256 with automatic pin assignment, seed 17. This checks feasibility only. No board bitstream or physical run |
| ASIC | [gds action](../.github/workflows/gds.yaml) | Tiny Tapeout CMOS5L flow. Precheck and gate tests are separate dependent jobs. A synthesis result alone does not establish closure |

## Reproduce the protocol experiments

The Python peers in [vectors.py](../test/vectors.py) generate inputs at
the synchronized lane boundary. They check the externally visible
schedule before writing vectors. The [Verilog scoreboard](../test/lane_tb.v)
then drives those samples into a real lane and compares epoch, PC, fault,
pin data and enable, queue depths, running state, duration, X, Y and the
oldest valid result. X/Z mismatches fail. The generator uses seed 0x52a17
and standard Python integers. It writes all vectors to `build/cycles.txt`.
Trace rows in `build/traces.json` are post-edge PC, sampled pins, output,
enable, fault and RX depth, in that order. They come from the model and
are checked against RTL during the run.

The suite covers correct and incorrect stops at 212, 217 and 222 clocks
per bit, the four SPI sampling edges, SPI target output, clock stretching,
stuck SCL, immediate SDA contention, I²C ACK/NACK and single-byte read.
It tests the 1-Wire reset length, decodes the digital USB sync and PID,
and exhausts a 392-point neighborhood of the pulse windows. A deliberately
nonterminating image must trip the watchdog and release its pins.
The random phase is additional instruction stress. Class coverage is
not branch, mutation or exhaustive state coverage.

The loopback test assembles the UART images, programs both lanes through
the actual host port and models a jumper from UIO0 to UIO4. It checks
four returned epoch-tagged bytes and a bad-stop fault, tests every
single-bit corruption of a 32-bit PUSH frame and resets both lanes.

The top-level live exchange test runs a ten-clock output on lane A and
stages a replacement in the middle of a long loop on lane B. It checks
pin levels and enables over 15,000 clocks, observes pending status and
then checks the new epoch. This tests digital independence. Board jitter,
pad skew and analog contention require different measurements.

## Formal scope

The lane assertions live next to the state they constrain in
[lane.v](../src/lane.v). They prove FIFO bounds, OD data masking,
exclusive staging versus pending, inactive output release, reserved
capacity, guarded publication, bank stability and fuel progress in a
frame, and release on fault. The formal model assumes reset at the
initial edge. It starts at the lane request bus. It excludes the SPI
deserializer, pad metastability and physical timing.

`formal/bind.py` emits data definitions from the actual assembler.
The build concatenates these between [Contracts.lean](../formal/Contracts.lean)
and [Binaries.lean](../formal/Binaries.lean). Lean checks the image prefixes,
open-drain masks, timing fields and pulse windows. The sequence theorem
covers arbitrary lists of measured lengths under the phase semantics.
The shift theorem uses Lean's bit-vector decision procedure. The build
prints selected axiom dependencies and changes the UART gate word in a
copy. The changed image must fail. The Lean layer does not prove that
every RTL transition refines these definitions. The independent RTL
assertions and cycle comparisons address different failure modes.

## Development and attribution

This is an AI-assisted design. OpenAI Codex developed the architecture,
RTL, firmware, assembler, verification code, proofs, interactive bench
and documentation from the project brief. Public designs were reviewed
for architectural tradeoffs. The implementation uses a different ISA,
host format and transaction model. No competing project's source,
layout or measured results are included. Independent human review and
hardware validation remain important before fabrication.

The CMOS5L configuration, test harness and physical workflow adapt the
[Apache-2.0 Tiny Tapeout Verilog template](https://github.com/TinyTapeout/ttihp-verilog-template/tree/231f26a58b8d2efbab25bef24b29c94362a431a3).
Changes include the top and source list, 6×4 allocation, 40 ns clock
constraint, test hookup and workflow triggers. Third-party tools and
PDK data remain under their own licenses.

## Reproduction links

[Digital, Lean, formal and FPGA run](https://github.com/Unlighter/ASIC-/actions/runs/51746310908)
and [independent UART reference](https://github.com/Unlighter/ASIC-/actions/runs/51744854245).
The FPGA run used 5,449 of 7,680 logic cells and no block RAM.
The routed internal clock estimate was 46.59 MHz against a 25 MHz
constraint. Automatic pin placement was intentional. This says nothing
about CMOS5L slack or external board timing.

The [receipt workflow](../.github/workflows/receipt.yml) takes a successful
Tiny Tapeout run, checks that the downloaded source and configuration
match the checkout, reads the gate and precheck XML, and records file
hashes alongside the flow metrics. Use the numeric Actions URL ID to
rebuild a receipt while the original artifacts are retained.
