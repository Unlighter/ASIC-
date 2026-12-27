# Verification record

## What a passing run establishes

| Layer | Reproduce | Evidence and scope |
|---|---|---|
| Top RTL | `make rtl` | cocotb programs through the external SPI pins. Checks reset, frame length and CRC errors, partial upload, OD mask, result epoch, overflow prevention, fault isolation and live exchange. The two link tests check enumeration, retries and a complete Ethernet response |
| Lane | `make vectors` | Icarus compares 88 bits of state after each of 1,133,894 clocks against an independent Python stepper. Includes all opcode classes, 39 images and seeded command traffic |
| Relay | `make protocols` | Icarus compares all 120 state bits plus transaction, status and debug signals on 3,052,185 edges. Includes 77 programs, example replays and reset cycles |
| Integrated stream | `make sustained` | Separate RTL test compiles an event rule, loads three images and checks every SPI result while the host stays quiet |
| Aligned requests | `make bursts` | USB full-speed and RMII at the pin boundary. External gates, two identical requests and four damaged cases each. [Delayed replay](links.md#two-clock-aligned-exchanges) |
| External decoding | `make decode` | 76 sigrok invocations on simulation samples, with repeated values, stacked decoders and input-only stimuli identified below |
| Temporal checks | `make timing` | OCaml reads binary words and follows branch paths for all 256 byte values on 17 fixed schedules. It rejects an off-by-one budget and an input-dependent program |
| Witness | `make windows` | JavaScript predicts 3,226 windows covering 1,948,440 synchronized sample clocks. Icarus checks the registered reply each clock, then the fault, position and completion count |
| Mutation | `make mutate` | 14 hand-selected changes to record addressing, comparison, diagnostics and play. Each must compile and then fail its scoreboard. A timeout or invalid build fails the job |
| Extended | `make campaign` | [367 operator changes](../evidence/mutations.csv) on lane and port replays and [44 more](../evidence/relay-mutations.csv) on Relay. `make generic` runs all nine pin tests after Yosys synthesis |
| Browser | `node test/lab.js` after vectors | 35,937 three-run inputs, exact response duration and start, matching Python image. `make bench` also opens the single-file export in headless Chrome. The studio simulator replays the lane vectors independently |
| RTL safety | `make formal` | ABC PDR checks the actual lane, recorder, USB and Ethernet blocks separately with arbitrary command, pin and program values following initial reset |
| Refinement | `make refinement` | SAT checks state transitions, assembled bridge behavior, USB descriptor bounds, port ownership and optimized logic |
| Synthesis | `make equivalence encoded` | Generic netlists with retained and recoded state machines. Different tool versions are pinned in the [workflow](../.github/workflows/equivalence.yml) |
| Processor trace | `make processor` | Compare every D input and output of the mapped Relay processor with its instruction model, then lift to all finite input lists |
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

## Relay and the external decoders

The [compiler comparison](../test/compiler.py) checks matching lowerings
of 135 structured sources and rejection of 21 invalid programs. The browser
test also changes a rule, steps to successive breakpoints and exports its
assembly. These tests sample the shared grammar.

The [processor harness](../test/router_tb.v) samples all register and
control state, queue outputs, selected debug byte and status. The first
16,363 clocks include arbitrary words and stalls. Then come 132,528
stream, 287,010 receiver, 537,675 line, 159,403 record, 115,130
structured-program and 576,205 serial transmitter clocks. The last
1,227,871 clocks reissue the demo peers, including one reset for each
of the 77 images. They overlap the protocol tests. The JavaScript CPU
checks every assembler image and every randomized state, then compares
pin edges, queue transfers and final registers across the 1,227,794
non-reset demo clocks. The packet peers and state steppers are separate
pieces of code. Their agreement is still subject to shared assumptions.

[decode.py](../test/decode.py) runs stock sigrok-cli 0.7.2 with
libsigrokdecode 0.5.3. Download the digital workflow artifact to inspect
`decoded/results.json`, raw samples and full annotation logs. Reproduce a
single check after `make decode` with the command below.

```sh
sigrok-cli -i build/decoded/modbus_request.raw -I binary:numchannels=8:samplerate=38400000 -P uart:tx=0:baudrate=38400:stop_bits=2.0,modbus
```

| Inputs to sigrok | Checks | What is asserted |
|---|---:|---|
| Lane outputs | 30 | Five byte patterns each on four SPI modes and two UART clock settings |
| Integrated tests | 6 | All 40 device packet bodies or handshakes in order, the full-speed DATA0 and CRC, UART stimulus and SPI result of the bridge, threshold stream and loopback I²C |
| Timed line profiles | 27 | Selected fields, raw bytes or bit sequences. The PS/2 decoder needs an extra edge, supplied by repeating the captured frame |
| Additional transmitters and duty cycle | 6 | MDIO writes, nine-bit UART, two LIN frames, four DMX levels, two correct Modbus CRCs and DShot PWM widths |
| Additional stacked decoders | 2 | MIDI Note On fields over UART and 24xx random byte read on the resolved I²C fixture. These reuse the note and register samples |
| Mixed or peer signals | 5 | JTAG with DUT TCK/TMS and peer TDO, resolved I²C, plus the CAN, DHT22 and I²S input stimuli |

For the USB device test, the decoder sees D+/D− only when the DUT
drives, with idle J otherwise. The [expected packet list](../test/usb-replies.txt)
is a regression snapshot. The cocotb host independently checks protocol
semantics. The receiver stimulus checks establish what the peer sent.
They cannot establish the correctness of the DUT decoder alone. The
CAN ACK belongs to the peer. The DShot repeat provides the rising edge
at the end of the last measured period. SK6812 RGBW and Sony SIRC
use the explicit waveform reference. No general compliance claim follows
from any of these measurements.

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
frames of all ten presets against the independent host packet routine.

The top-level tests exercise the serializer, the two synchronizers,
repeat, capture overflow, first-error reporting and the [three-pass I²C
fixture](witness.md). Capture uses the actual input pins. The fixture
compares all 52 rows to the saved recording, reads both result queues
and checks the exact marker duration. The fixture assumes ideal pull-ups.

## Trying to break the tests

The [extended workflow](https://github.com/Unlighter/ASIC-/actions/runs/51991549020)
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
| [Relay](../test/router_mutants.py) | 44 | 44 |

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

A fifth [PDR job](../formal/queues.vh) follows symbolic entries in
both lane FIFOs through arbitrary simultaneous operations. It checks
order and contents up to consumption, reset or abort. It cannot force an
external consumer to make progress.

### Transition and synthesis checks

* [The transition monitor](../formal/step.vh) compares the full processor
  state across one arbitrary edge. Reversing host priority, PC direction
  or subtraction must yield counterexamples.
* [The bridge invariant](../formal/bridge.vh) takes the ROM from the
  assembler. For every sequence of accepted queue transfers it checks
  which sums are owed, routing, rejection counts and the prohibition on
  accepting another byte before a pending send. Without stalls or reset
  a valid third byte leads to a send within ten clocks. A host or full
  output queue can postpone it indefinitely. Changing the branch, sum
  or destination must fail. The proof assumes instruction delivery from
  the selected ROM and interprets the queue success flag at the interface.
* [The fabric check](../formal/fabric.vh) establishes invariants on the
  shared store, host priority, framing errors, lease release and output
  masking. [USB induction](../formal/descriptor.vh) bounds descriptor
  reads while the transmitter consumes a byte. Making the device descriptor
  one byte too long or shifting the HID offset must fail.
* [The combinational check](../formal/logic.py) cuts 4,374 state bits
  and compares all next-state and 24 external output functions before
  and after another optimization and technology mapping pass. It uses
  common zero completion of undefined values and a synchronized model
  of asynchronous reset.
* [Sequential comparisons](https://github.com/Unlighter/ASIC-/actions/runs/51988568383)
  retain FSM encodings in one run and use Yosys's encoding map in the
  other. The first proved 4,881 comparison points. The second proved
  4,555. Synthesis removes two USB source indicators whose byte value
  is always zero. [The adapter](../formal/encoded.py) adds seven observable
  selector predicates to both sides. The circuit still drives its own
  outputs. Both comparisons resolve out-of-range variable slices the
  same way before splitting. `equiv_induct -seq 1` checks non-divergence
  after agreement. It does not prove initial synchronization or compare
  against the physically routed library cells.

### Relay in Lean

The [trace proof](../formal/Processor.lean) compares a register-machine
model to a complete Yosys translation of [Relay](../src/relay.v). Run
`make processor` with Lean 4.19.0 and Yosys 0.52. The
[workflow](https://github.com/Unlighter/ASIC-/actions/runs/51991052664)
retains the generated `Processor.lean` and the input netlist JSON.

* [processor.py](../formal/processor.py) checks every port, the clock and
  the set of 120 D flip-flops. It follows each next-state and output
  cone through two-input logic, inverters and multiplexers. An unknown
  driver or unsupported gate on those paths stops generation.
* Lean proves equality for 45 output bits, 56 control-state bits and
  eight register bytes. All 120 state and 56 non-clock input bits are
  universally quantified. A byte recombination lemma covers the entire
  register file. Function equality then gives `Processor.trace` for
  **any finite input list**, with pre-edge observations and final state.
  Both machines start in the same arbitrary state. No reset, legal opcode,
  fairness or successful-transfer premise is needed.
* The theorem allows arbitrary instruction data, pin samples and transaction
  responses. It says nothing about whether a particular environment eventually
  responds. FIFOs, synchronizers, instruction memory, the compiler and the
  routed chip are outside this proof. It assumes binary values and synchronous
  clocks. The translator, bit ordering, Yosys and Lean native reduction are
  trusted. The build prints the theorem's axiom dependencies.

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
configuration changes, and interrupt toggle.
[Sixteen more](../formal/Relay.lean) cover the register ALU, bridge
test, control flow, masked output, queue and host arbitration, lease
requirements and output safety. The generated expressions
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
copy. The changed image must fail. These firmware contracts do not establish a whole-chip refinement theorem. The independent RTL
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

[Digital, Lean, formal and FPGA run](https://github.com/Unlighter/ASIC-/actions/runs/51991548995),
[extended checks](https://github.com/Unlighter/ASIC-/actions/runs/51991549020)
and [independent UART reference](https://github.com/Unlighter/ASIC-/actions/runs/51744854245).
The FPGA run used 4,750 TRELLIS_COMB and 1,142 TRELLIS_FF cells, with no DP16KD blocks.
The routed internal clock estimate was 66.52 MHz against a 40 MHz
constraint. Automatic pin placement was intentional. This says nothing
about CMOS5L slack or external board timing.

The [receipt workflow](../.github/workflows/receipt.yml) takes a successful
Tiny Tapeout run, checks that the downloaded source and configuration
match the checkout, reads the gate and precheck XML, and records file
hashes alongside the flow metrics. Use the numeric Actions URL ID to
rebuild a receipt while the original artifacts are retained.
