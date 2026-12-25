# Rivet

**Two independent four-pin processors for timing-sensitive interfaces.**
Each can accept a replacement program while the current one is still
driving a transaction. A lane can check an input sequence, withhold a
response on failure and identify the instruction that rejected it.

[![Checks](https://github.com/Unlighter/ASIC-/actions/workflows/verify.yml/badge.svg)](https://github.com/Unlighter/ASIC-/actions/workflows/verify.yml)
[![UART](https://github.com/Unlighter/ASIC-/actions/workflows/parrot.yml/badge.svg)](https://github.com/Unlighter/ASIC-/actions/workflows/parrot.yml)

**[Download the checked CMOS5L layout](evidence/Rivet-CMOS5L.zip)** · [Physical results](docs/physical.md) · [9 prechecks and 3 gate tests](https://github.com/Unlighter/ASIC-/actions/runs/51756855843)

[Architecture and ISA](docs/architecture.md) · [Board guide and firmware](docs/bench.md) · [Verification](docs/verification.md) · [Datasheet](docs/info.md)

## Can a pulse that's one clock too short trigger a reply?

Open [lab/index.html](lab/index.html) from a local checkout. Select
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

The [22 examples](firmware/) include four SPI modes, a target, UART TX,
RX and autonomous ACK, I²C, 1-Wire, quadrature, an LED waveform, pulse
recognition and a digital USB low-speed ACK. The [catalogue](docs/bench.md)
distinguishes transactions, byte primitives and waveform experiments.

## Build and reproduce

Run `python3 tools/verify_archive.py` to check the committed physical bundle offline.

Use Python 3.11, Icarus Verilog, Verilator, Yosys, Make, OCaml and Node.
The assembler and model use the Python standard library. Only the
top-level RTL simulation needs cocotb.

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r test/requirements.txt
make check
make proof      # Lean via elan, version selected by lean-toolchain
make formal     # SymbiYosys and ABC
make fpga       # Yosys and nextpnr-ice40, feasibility only
```

The [verification workflow](.github/workflows/verify.yml) builds
`digital` with 65-byte images, the standalone HTML bench, trace data,
synthesis log, cocotb results and a waveform. [The Parrot job](.github/workflows/parrot.yml)
runs the separate UART oracle. See [verification](docs/verification.md)
for the proof boundaries and reproduction notes.

## Hardware target

Tiny Tapeout IHP SG13CMOS5L, 6×4 tiles, 25 MHz target. The
[physical workflow](.github/workflows/gds.yaml) runs the Tiny Tapeout
hardening, precheck and gate-level jobs. The selected layout achieved +21.480 ns worst setup and +0.106 ns
worst hold with zero reported slew, capacitance and fanout violations.
These are post-route estimates. This design has no silicon measurements.

This project targets the [Jane Street protocol emulator ASIC competition](https://blog.janestreet.com/protocol-emulator-asic-competition/).
See [design provenance and AI use](docs/verification.md#development-and-attribution).
Apache-2.0. See [LICENSE](LICENSE).
