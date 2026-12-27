# Field trials on the frozen chip

This is the test plan for the [released layout](physical.md).
The silicon inputs, including every RTL file and the extracted netlist,
are already fixed in the [release](https://github.com/Unlighter/ASIC-/tree/1ccb4913f9b8f42989654350a1e704074f46bb04).
The controller, new programs, compilers and tests may change. The challenge
is to try **every** item in the list. Record misses and constraints as
well as successes. This is a deliberate engineering selection.

| Experiment | Pass condition |
|---|---|
| Manchester, differential Manchester, biphase mark, biphase space | Encode both half cells at actual pins, decode to the starting data, detect a forbidden pair where the code has one |
| Coded mark inversion, NRZI, five-ones stuffing | Check the serial output against an independent oracle and recover the data after decoding |
| Bit corruption and strobe jitter | Reproduce from a seed and demonstrate local recovery after a detected error with no reload |
| CRC-5/USB, CRC-7/MMC, CRC-8/MAXIM-DOW, CRC-15/CAN, CRC-16/ARC, CRC-24/OPENPGP and CRC-32/ISO-HDLC | Check standard vectors, a damaged record and a valid retry on the same running image |
| Physical evidence | Run representative programs on the released gate netlist and identify exactly which cases ran |

These are clocked digital coding and checking tasks. They exclude clock
recovery, analog behavior, bus arbitration and complete packet stacks.
A code that admits every received string cannot detect arbitrary changes.

## Results

[Offline viewer](../lab/Field.html) · [Original plan](https://github.com/Unlighter/ASIC-/blob/3fa3343062ea4a2dee02b4689f151c367964bc93/docs/field.md) · [Pin and proof jobs](https://github.com/Unlighter/ASIC-/actions/runs/52092136265) · [Decoder edits](../evidence/decoder-edits.csv)

Save Field.html locally and open it. The first trace shows a malformed
Manchester pair. Both half cells are zero. The program consumes the pair,
raises the error output and emits no data. Choose **Next** to see a valid
message after that fault. Use **Fit** for the full trace or **Detail** to
inspect a strobe. Export CSV includes original clock numbers.

The tests compile programs for the [40 MHz release](physical.md).
They need neither the Reach memory nor changes to the processor.
The 47 digital pin sequences cover 14 programs for seven line codes
and seven single-record CRC comparators. Encoding and decoding run as
separate uploads. An independent Python implementation supplies expected
symbols. A physical decoder needs a bit or half-cell strobe from a
source or a clock recovery circuit. The two halves of a transmitted
symbol need not meet the timing of a particular external standard.

| Code | TX words | RX words | Convention |
|---|---:|---:|---|
| Manchester | 21 | 29 | Zero sends 01, one sends 10 |
| Differential Manchester | 26 | 56 | Zero changes the level at the start, both change at the middle |
| Biphase mark | 42 | 56 | Boundary transition and a middle transition on one |
| Biphase space | 42 | 56 | Boundary transition and a middle transition on zero |
| Coded mark inversion | 42 | 56 | Zero sends 01, marks alternate 11 and 00 |
| NRZI | 18 | 26 | Zero changes the level. No invalid symbols |
| Five-ones stuffing | 53 | 58 | Insert zero immediately after the fifth consecutive one |

## Routed replay

The [pin job](https://github.com/Unlighter/ASIC-/actions/runs/52092136265/job/161073162966)
passed all 47 sequences. The local run also matched every sample of the
four processor outputs for **745,865 clocks**, including SPI uploads.
The SHA-256 of both one-byte-per-clock output files was
`e0983bc3c181f4464b8944ad958e2a8576f234b992680e6d61e398a3142d8d6e`.
The low nibble holds UO4 through UO1. See the reproduction notes below
for the standard-cell model assumptions.

### Program a different code

A row contains one entry for each input bit. Each entry holds a destination
state and a string of zero, one or two output bits. An exclamation mark
raises the error pin. A one-state inverter is `[[[0,"1"],[0,"0"]]]`.
The encoder and decoder begin in state zero. The compiler shares common
output sequences and rejects programs larger than 64 words.

```sh
mkdir -p build
python3 tools/symbols.py --code mark --rx --dump >build/mark.json
python3 tools/symbols.py --table build/mark.json --binary build/mark.relay >build/mark.rr
python3 tools/checkword.py iso32 --target 0xcbf43926 --binary build/crc.relay >build/crc.rr
```

Load one binary with `Link(port).relay(...)` as in the
[controller guide](relay.md#load-a-board). Keep UI3 low while loading.
UI3 is input strobe, UI4 is data. Keep the bit stable across the high
interval. The pin fixture varies high time over 42…54 clocks and low time
over 58…70 clocks. The default output strobe on UO1 lasts 16 clocks.
Sample UO2 while UO1 is high. UO3 indicates a forbidden symbol. An alarm
returns the decoder to state zero, so the sender must restore the same
line convention after an error. A shifted pair boundary needs external
resynchronization. There is no automatic phase detection.

### Check records from one to 32 bits of CRC

The same pins now have a different role. Mark the last input bit with UI5
high. Allow at least 100 clocks per bit with stable data and final marker.
UO1 indicates completion, UO2 a match, UO3 a mismatch. R6 and R7 count
records and failures modulo 256. R0 through R3 hold the left-aligned
unfinalized remainder, most significant byte first. A fixed target
compares the record digest. Use the appropriate residue for a check
that includes the transmitted checksum.

The [compiler](../tools/checkword.py) accepts width, polynomial without
its leading term, initial state, reflected or direct byte order, final
XOR and expected result. Feed the input bits in that order. It synthesizes
the check into register shifts, branches and XOR operations. This costs
processor cycles and depends on the input strobe. Seven named profiles
check the standard ASCII input `123456789`, a seeded one-bit corruption
and the unmodified message again. A separate ISA-model test covers
every width in both bit orders.

### Why valid traffic missed 182 edits

[The Lean proof](../formal/Symbols.lean) composes a transmission step
with the corresponding zero or more receive steps. It checks the initial
state pair, closure on both possible bits at every reachable boundary and
exactly one correct decoded bit per complete symbol. Induction then covers
all finite input streams. The hypotheses apply to the generated tables.
Separate checks run each compiled transition through the processor model.
The proof does not include the compiler, clocks or physical circuit.

The [edit campaign](../test/symbols_check.py) changes one decoder
destination or output at a time. Two breadth-first searches distinguish
three outcomes among 526 edits.

* 340 have a shortest counterexample on a correctly encoded payload.
* 182 survive every clean round trip but change an output or error on an
  unrestricted wire stream. Suppressing the Manchester alarm for 00 is
  one example. The viewer can replay each shortest witness.
* Four produce the same outputs on all input sequences. These edits
  exchange two biphase error states whose next output and recovery are
  identical for either input bit.

These are finite-machine edits. They are separate from the RTL mutation
campaign. The result counts changed behavior on the abstract interface,
including empty outputs and errors.

## Two further experiments on the same processor

### Replace a lane through UART

[Loader source](../field/load.rr) · [Pin test](../test/reprogram.py)

After a normal SPI boot, lane A accepts 1 Mbaud 8N1 on UIO0. Relay
recognizes D5, reads 32 groups of three bytes and generates BEGIN,
APPEND and COMMIT for lane B. Each group carries a big-endian word
and its SPI frame CRC. Relay sends 34 commands through an **external
three-wire loopback**. Connect UO1 to UI0, UO2 to UI1 and UO3 to UI2
only after disconnecting the external SPI master. Never connect two
active drivers. Keep CS high during handover. The pin test models the
jumper with one sample of each falling clock edge.

```sh
python3 tools/rivet.py field/rx.rv -o build/receiver.bin
python3 tools/relay.py field/load.rr -o build/loader.relay
python3 tools/serial_load.py firmware/uart_transform.rv build/update.bin
```

Load the receiver onto A and the loader onto Relay. Start with B
driving a safe idle value. Send the 97 bytes of update.bin on UIO0.
UO4 indicates that the loader attempted a commit. Verify the new service
on its pins. The test deliberately damages word 17. B retains the old
output because fewer than 32 writes succeeded. A full retry replaces B
and its UART responder transforms 35 hex into 93 hex. A stays at its
original epoch.

Use only known bench images. The test assumes a complete byte stream,
correct framing and a working loopback. A missing byte can leave the
loader waiting for the rest of the image. Reset and reload after such an
interruption. The loader supports push-pull images only. Frame CRC is a
transmission check and provides no authentication.

### Repeat a wire fault

[Fault generator](../field/faults.rr) · [Pin test](../test/fault_injector.py)

UI3 and UI4 provide input strobe and data. An eight-bit shift register
with feedback polynomial 11D hex selects flips and adds delay before the
output strobe. UO1 strobes UO2 for eight clocks. UO3 marks a flip. UO4
signals a timeout after 96 unsuccessful polling iterations. Release
the input strobe before sending the next bit. With seed 63 hex, the
test visits all 255 nonzero states, flips 31 bits and measures twelve
distinct offsets from 29 to 51 clocks. Holding the strobe high triggers
a timeout without duplicating the bit. Two complete runs must produce
identical traces. This is a dedicated test program, so it occupies Relay.

## USB receiver margins

[Measured grid](../evidence/rates.csv) · [Sweep generator](../test/rate.py)

For each receiver, test 21 rate offsets from −10% through +10%, eight
initial fractional phases, six eight-byte payloads and both a valid and
damaged data CRC. This makes 4,032 isolated receiver trials. A rational
phase accumulator varies integer symbol durations without rounding
away cumulative drift.

| Receiver | Integer percentage points with every case correct | First failing offsets |
|---|---|---|
| Release low speed, 16 samples per bit | −6 through +6 | −7 and +7 |
| Reach full speed, four samples per bit | −6 through +3 | −7 and +4 |

No bad CRC was accepted in this grid. Outside the passing intervals,
valid packets were missed. This digital experiment bypasses the pad
synchronizers. It measures six selected patterns and eight phases,
not a guaranteed frequency tolerance or USB certification.

## Reproduce

```sh
make field-proof       # Includes the decoder edit report and Lean 4.19.0
make field-gates       # Includes field RTL, UART reload and fault generator
PYTHONPATH=tools python3 tools/field_view.py
cmp build/field/Field.html lab/Field.html
python3 reach/integrate.py
python3 test/rate.py
cmp build/rates.csv evidence/rates.csv
```

Use `make field` for RTL alone. The sampled output includes four processor
bits at every clock, including upload intervals. The gate job checks the
release archive and downloads the corresponding IHP models. Icarus
does not drive delayed setup/hold arguments, so the functional replay
uses direct inputs for those models. It keeps the netlist intact. This
comparison excludes propagation delays. The UART loader and fault
injection cases are RTL only, separate from the 47 line and CRC tests.
