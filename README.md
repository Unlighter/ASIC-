# Rivet

**Teach a four-wire exchange, then check every sample in hardware.**

Two programmable lanes can talk to each other while a third engine,
Witness, records the bus. Append a reply to the captured request.
On the next transaction, Witness checks every selected bit and the
length of the window before issuing the reply. A one-clock error
suppresses the entire response and leaves a readable failure position.
Neither lane has to stop for the host to read it.

[![Checks](https://github.com/Unlighter/ASIC-/actions/workflows/verify.yml/badge.svg)](https://github.com/Unlighter/ASIC-/actions/workflows/verify.yml)
[![UART](https://github.com/Unlighter/ASIC-/actions/workflows/parrot.yml/badge.svg)](https://github.com/Unlighter/ASIC-/actions/workflows/parrot.yml)

[Download the offline bench](https://raw.githubusercontent.com/Unlighter/ASIC-/main/lab/Rivet.html) · [Experiment guide](docs/witness.md) · [Physical results](docs/physical.md)

[Download GDS and reports](evidence/Rivet-CMOS5L.zip) · [10 prechecks](https://github.com/Unlighter/ASIC-/actions/runs/51783283453) · [Six gate tests](https://github.com/Unlighter/ASIC-/actions/runs/51795040708) · [Three timed replays](https://github.com/Unlighter/ASIC-/actions/runs/51795412303)

[Architecture and ISA](docs/architecture.md) · [Board guide and firmware](docs/bench.md) · [Verification](docs/verification.md) · [Datasheet](docs/info.md)

## A 55 µs experiment

Save [Rivet.html](lab/Rivet.html) and open it locally. No network, board
or toolchain is needed. Select **I²C · RTL capture**. Both ends of the
transfer are [Rivet programs](firmware/). The recorder saw a write to
address 0x50, data 0x36, two ACKs and STOP. The 2,200 sampled clocks
fit in 52 rows. The 53rd row is a 200 ns reply.

Press **+1 clock**. Even with all the data correct, the extra sample
prevents the reply. Choose **Exact**, then **Flip a bit**. The status
identifies the first bad clock and its row. Save the waveform as VCD
or export the SPI upload. [The pin-level test](test/test.py) drives
this exchange, reads back every row, and checks the reply on UO4.

![Offline bench with an eight-clock request, a low boundary and six reply samples](docs/bench.png)

### Which pins matter?

```sh
python3 tools/learn.py examples/fixture.json
```

Two accepted recordings differ on the fourth pin. The compiler
selects mask 7, checks three counterexamples and emits a loader
transcript. The rejection clocks are 5, 7 and 8. If a negative trace
still matches every invariant pin, no fixed pin mask can separate it.
The tool refuses the program and points to the example.

### What if the timing is allowed to vary?

Switch to **Pulse teacher** and select
**Early edge**. A five-clock high ends before the first window opens.
The lane records fault 7 and releases its pins. Restore **Valid** to see
a 640 ns pulse. Drag the cursor across a transition to see which
instruction consumes that sample. Both source and machine image export
directly from the browser.

The default example learns a recognizer from three accepted traces and
three counterexamples. Try adding `8 11 14` to Reject. No combination
of independent width bounds can separate it from the accepted examples.
The compiler refuses to generate an image, instead of silently widening
the match.

```sh
python3 tools/teach.py examples/knock.json > reply.rv
python3 tools/rivet.py reply.rv -o reply.bin
```

```text
gate auto zz0z
if 0 0 idle
width 0 1 5 9
width 0 0 8 12
width 0 1 11 15
set 1 1 16
set 1 0 1
idle: end
```

The first sample of each run belongs to the preceding instruction.
The three windows therefore accept 6–10, 9–13 and 12–16 observed clocks.
The model starts at detection. Physical asynchronous inputs have additional
sampling uncertainty.

## What changes without changing silicon

* A UART receiver checks the stop sample before queuing the byte. A framing
  error releases the lane and leaves the partial byte unpublished.
* A full-duplex SPI controller reserves space before asserting CS. A full
  result queue delays the next frame without stretching a running transfer.
* An I²C address probe waits for the resolved clock and checks SDA during
  each transmitted one. A competing low releases the bus before another
  clock. A second image implements an addressed one-byte read.
* A host can upload a new program, including a new open-drain mask, while
  both lanes run. Program exchange uses a one-clock release interval.
  Queued results carry an image tag.

The [28 lane images](firmware/) include four SPI modes, a target, UART TX,
RX and autonomous ACK, I²C controller and target, 1-Wire, quadrature, an LED waveform, pulse
recognition and a digital USB low-speed ACK. The [eight bench experiments](docs/witness.md) also include a
precomputed low-speed IN transaction and 10 Mbit/s Manchester symbols.
These require externally aligned digital samples. USB enumeration and
a full Ethernet frame path are outside the design. The [catalogue](docs/bench.md)
distinguishes transactions, byte primitives and waveform experiments.

## Build and reproduce

Run `python3 tools/verify_archive.py` to check the selected physical bundle offline.

Use Python 3.11, Icarus Verilog, Verilator, Yosys, Make, OCaml and Node.
The assembler and model use the Python standard library. Only the
top-level RTL simulation needs cocotb.

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r test/requirements.txt
make check
make windows    # browser predictions against Verilog
make mutate     # 14 negative controls
make proof      # Lean via elan, version selected by lean-toolchain
make formal     # SymbiYosys and ABC
make fpga       # Yosys and nextpnr-ecp5, feasibility only
```

The [verification workflow](.github/workflows/verify.yml) builds
`digital` with 65-byte images, the standalone HTML bench, trace data,
synthesis log, cocotb results and a waveform. [The Parrot job](.github/workflows/parrot.yml)
runs the separate UART oracle. See [verification](docs/verification.md)
for the proof boundaries and reproduction notes.

## Hardware target

Tiny Tapeout IHP SG13CMOS5L, 8×4 tiles, 40 MHz system clock.
The [physical workflow](.github/workflows/gds.yaml) runs hardening,
precheck and gate simulation. Match the clock to the selected firmware.
The original UART pair uses 25 MHz and the native pair uses 40 MHz.
The selected layout passed precheck and reports +12.642 ns worst
setup and +0.106 ns worst hold. All six pin tests passed in each of
three delay simulations. No silicon measurements are available.

![Selected 8×4 GDS placement by cell family](docs/placement.svg)

This project targets the [Jane Street protocol emulator ASIC competition](https://blog.janestreet.com/protocol-emulator-asic-competition/).
See [design provenance and AI use](docs/verification.md#development-and-attribution).
Apache-2.0. See [LICENSE](LICENSE).
