# Verification record

## What a passing run establishes

| Layer | Reproduce | Evidence and scope |
|---|---|---|
| Top RTL | `make rtl` | cocotb programs through the external SPI pins. Checks reset, frame length and CRC errors, partial upload, OD mask, result epoch, overflow prevention, fault isolation and live exchange. The two link tests check enumeration, retries and a complete Ethernet response |
| Lane | `make vectors` | Icarus compares 88 bits of state after each of 1,066,870 clocks against an independent Python stepper. Includes all opcode classes, 38 images and seeded command traffic |
| Temporal checks | `make timing` | OCaml reads binary words and follows branch paths for all 256 byte values on 17 fixed schedules. It rejects an off-by-one budget and an input-dependent program |
| Witness | `make windows` | JavaScript predicts 2,500 windows covering 1,659,267 synchronized sample clocks. Icarus checks the registered reply each clock, then the fault, position and completion count |
| Mutation | `make mutate` | 14 hand-selected changes to record addressing, comparison, diagnostics and play. Each must compile and then fail its scoreboard. A timeout or invalid build fails the job |
| Extended | `make campaign` | [367 operator changes](../evidence/mutations.csv) tested against lane or port replays. `make generic` runs all eight pin tests after Yosys synthesis |
| Browser | `node test/lab.js` after vectors | 35,937 three-run inputs, exact response duration and start, matching Python image. `make bench` also opens the single-file export in headless Chrome. The studio simulator replays the lane vectors independently |
| RTL safety | `make formal` | ABC PDR checks the actual lane, recorder, USB and Ethernet blocks separately with arbitrary command, pin and program values following initial reset |
| Lean | `make proof` | Assembled pulse and UART words, interval and sequence semantics, queue arithmetic, shift round-trip, bank selection, watchdog arithmetic, run encoding, masked trace equivalence and pin rules |
| Serial reference | [UART oracle](../.github/workflows/parrot.yml) | A Parrot VM program emits every 8N1 string. Python compares the full line value and OE for each of the 217 clocks per symbol |
| FPGA | `make fpga` | Place and route the wrapper on an ECP5 25K CABGA381 with automatic pin assignment, seed 17. This checks feasibility only. No board bitstream or physical run |
| ASIC | [gds action](../.github/workflows/gds.yaml) | Tiny Tapeout CMOS5L flow. Precheck and gate tests are separate dependent jobs. A synthesis result alone does not establish closure |

## Reproduce the protocol experiments

The Python peers in [vectors.py](../test/vectors.py) generate inputs at
the synchronized lane boundary. They check the externally visible
schedule before writing vectors. The [Verilog scoreboard](../test/lane_tb.v)
then drives those samples into a real lane and compares epoch, PC, fault,
pin data and enable, queue depths, running state, duration, X, Y, the saved byte and the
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

## Recorder checks

The host tests independently decode 2,048 IN tokens, 516 DATA packets
and all 256 Manchester bytes. The USB test reverses the register
orientation and checks the residue after the received CRC. The trainer
is compared with all 15 nonzero masks for each of 4,096 one-symbol
training triples. These are digital checks on the host encoders.

The [window suite](../test/witness.js) sends the actual browser model's
predictions to [Icarus](../test/window_tb.v). The model starts from
whole arrays of input samples. The hardware uses a row address and an
offset. Tests vary mask, split, gate length, store occupancy and the
position of a changed input. Cases include a single clock, a full store,
a split 4,097-clock run and a missing final sample at offset 4,095.
The [Python check](../test/scenes_check.py) compares the exported SPI
frames of all eight presets against the independent host packet routine.

The top-level tests exercise the serializer, the two synchronizers,
repeat, capture overflow, first-error reporting and the [three-pass I²C
fixture](witness.md). Capture uses the actual input pins. The fixture
compares all 52 rows to the saved recording, reads both result queues
and checks the exact marker duration. The fixture assumes ideal pull-ups.

## Trying to break the tests

The [extended workflow](https://github.com/Unlighter/ASIC-/actions/runs/51914906147)
first requires the unmodified design to pass. The lane vectors include
a partial seal, a 33rd word, bad publication and pre-edge host replies.
The two extended host transcripts exercise legal traffic and invalid
sequences. They also record module inputs and outputs at the tested
RTL boundaries. [The replay](../test/repeat.v) checks an unmodified
module before substituting any changes. Its separate MAC exercise
changes the transmit word after the first sample of each bit, a stronger
condition than the frozen integrated store imposes.

[The campaign](../test/campaign.py) changes one occurrence at a time of
the listed logical, comparison, XOR and arithmetic operators. It skips
comments and the FORMAL section. A kill requires a specific scoreboard
mismatch in a successfully compiled simulation. Timeouts, compilation
failures, missing vectors and unexpected exits fail the job. The CSV
locates each source edit by line and column and records the first
divergent clock. Clocks are local to each replay, including the
additional MAC hold test.

| Replay | Changes | Detected |
|---|---:|---:|
| Lane | 94 | 94 |
| USB | 175 | 175 |
| Ethernet | 98 | 98 |

This set is a regression target. The tests were refined against its
survivors. The score cannot estimate detection on unseen defects.
A changed internal cycle or diagnostic counts even if a bus peer
would see the same eventual packet. Port replay uses the checked RTL
run as a reference. Independent host assertions establish expected
wire behavior for the tested exchanges. The separate 14 hand-written
Witness regressions use the browser predictions.

## Formal scope

The lane assertions live next to the state they constrain in
[lane.v](../src/lane.v). They prove FIFO bounds, OD data masking,
exclusive staging versus pending, inactive output release, reserved
capacity, guarded publication, bank stability and fuel progress in a
frame, and release on fault. The formal model assumes reset at the
initial edge. It starts at the lane request bus. It excludes the SPI
deserializer, pad metastability and physical timing.

The [recorder assertions](../src/witness.v) check store, split and address
bounds, silence on fault and rejected boundaries, and the source of each
registered playback value. Its PDR model uses arbitrary sampled inputs
after initial reset. It does not establish eventual triggering.

[The port properties](../formal/ports.py) are inserted into temporary
copies of the modules. USB checks reset, output legality, address
changes, configuration and persistence of an unacknowledged report.
Ethernet checks output enable, mutual exclusion, launch after the
quiet interval, the prerequisites for a hit count increment and a
transition at every transmitted bit center. ABC PDR runs after
flattening, mapping and replacing undefined bits with arbitrary values.

### Lean on synthesized logic

[The extractor](../formal/extract.py) maps selected modules from the
actual Verilog to Yosys simple gates. It walks the driver graph back to
named inputs. For next-state properties it starts at the D input of a
positive-edge state flop, after expanding synchronous reset and enable.
The translator checks drivers, gate types, clock and cut points. Where
a synthesis don't-care occurs on an admitted mux input, the generated
term uses a free bit. The proof must work for each choice.

[Sixteen word-level theorems](../formal/Links.lean) independently specify
the two ALU outputs, saved byte and publication guard, CRC5, CRC16 and
FCS updates, PID and residue qualification, receive commit, stuffing,
NRZI polarity, Manchester output, Ethernet hit predicate, address and
configuration changes, and interrupt toggle. The generated expressions
are rebuilt on each run. Changing one tap of the Ethernet polynomial
must cause a Lean counterexample. The inputs are universal at the named
boundaries. For example, a theorem about a status ACK assumes the
input PID and transaction-state bits supplied to that logic. This does
not certify the complete USB host/device system or the routed netlist.
The trust boundary includes Yosys, the translator and Lean's
`bv_decide` native reduction. Selected axiom lists print during the build.

### Lean on firmware and contracts

`formal/bind.py` emits data definitions from the actual assembler.
The build concatenates these between [Contracts.lean](../formal/Contracts.lean)
and [Binaries.lean](../formal/Binaries.lean). Lean checks the image prefixes,
open-drain masks, timing fields and pulse windows. The sequence theorem
covers arbitrary lists of measured lengths under the phase semantics.
For arbitrary lists of four-bit samples, Lean shows that serial
masked comparisons accept exactly equal projections, that the gate
lengths must agree and that removing an identical prefix preserves
the verdict. The shift theorem uses Lean's bit-vector decision procedure. The build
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
Changes include the top and source list, 8×4 allocation, 25 ns clock
constraint, test hookup and workflow triggers. Third-party tools and
PDK data remain under their own licenses.

## Reproduction links

[Digital, Lean, formal and FPGA run](https://github.com/Unlighter/ASIC-/actions/runs/51923943096),
[extended checks](https://github.com/Unlighter/ASIC-/actions/runs/51916078245)
and [independent UART reference](https://github.com/Unlighter/ASIC-/actions/runs/51744854245).
The FPGA run used 3,793 TRELLIS_COMB and 1,013 TRELLIS_FF cells, with no DP16KD blocks.
The routed internal clock estimate was 68.87 MHz against a 40 MHz
constraint. Automatic pin placement was intentional. This says nothing
about CMOS5L slack or external board timing.

The [receipt workflow](../.github/workflows/receipt.yml) takes a successful
Tiny Tapeout run, checks that the downloaded source and configuration
match the checkout, reads the gate and precheck XML, and records file
hashes alongside the flow metrics. Use the numeric Actions URL ID to
rebuild a receipt while the original artifacts are retained.
