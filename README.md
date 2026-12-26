# Rivet

**Run the same stateful device on two buses. Check a third exchange to the clock.**

Rivet fits two programmable transaction engines and an independent
waveform recorder into 8×4 Tiny Tapeout tiles. A host can replace one
program while the other runs. The lanes compute replies from incoming
data and saved state. The shared port can instead serve a low-speed
USB HID device or check and answer Manchester Ethernet frames.

[![Checks](https://github.com/Unlighter/ASIC-/actions/workflows/verify.yml/badge.svg)](https://github.com/Unlighter/ASIC-/actions/workflows/verify.yml)
[![UART](https://github.com/Unlighter/ASIC-/actions/workflows/parrot.yml/badge.svg)](https://github.com/Unlighter/ASIC-/actions/workflows/parrot.yml)

[Download the offline bench](https://raw.githubusercontent.com/Unlighter/ASIC-/main/lab/Rivet.html) · [Experiment guide](docs/witness.md) · [Physical results](docs/physical.md)

[GDS and reports](evidence/Rivet-CMOS5L.zip) · [10 prechecks](https://github.com/Unlighter/ASIC-/actions/runs/51913623466) · [Eight gate tests](https://github.com/Unlighter/ASIC-/actions/runs/51923943142) · [Three timed replays](https://github.com/Unlighter/ASIC-/actions/runs/51923943135)

[Architecture and ISA](docs/architecture.md) · [Board guide and firmware](docs/bench.md) · [Verification](docs/verification.md) · [Datasheet](docs/info.md)

## See it run

[Watch the 48-second walkthrough](docs/Rivet-demo.mp4) ·
[Open the IDE guide](docs/studio.md) · [USB and Ethernet](docs/links.md)

Save [Rivet.html](lab/Rivet.html) locally. Select **Lane IDE**, then
**Counter demo**. Two independent masters send 85, 00 and 00 hex.
Both lanes finish at 07. One answers over SPI, the other over UART.
Change the increment in [counter.json](examples/counter.json) and
compile both again without touching the RTL.

```sh
python3 tools/endpoint.py examples/counter.json spi > responder.rv
python3 tools/rivet.py responder.rv -o responder.bin
```

The [verification record](docs/verification.md) includes an independent
browser model, 1,066,870 lane clocks, 2,500 waveform windows,
[367 single-site mutations](evidence/mutations.csv) and 14 recorder
regressions. Sixteen Lean properties use gates extracted by Yosys from
the submitted RTL. The build also changes an Ethernet CRC tap and
requires Lean to find a counterexample.

### Follow a lost USB acknowledgment

Choose **Pin traces** and select **USB · lost interrupt ACK**. The host
changes the report pins between polls. The waveform shows the device
repeating the original packet. Drag the cursors to measure the interval
or download the trace as VCD. These are samples from a passing RTL
simulation. All 12 windows can be regenerated with `make captures`.

![Two identical USB interrupt responses with a changing report input](docs/retry.png)

## A 55 µs experiment

Switch to **Witness** and select **I²C · RTL capture**. Both ends of the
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

The [38 lane images](firmware/) include four SPI modes, UART transmit
and receive, I²C controller and target, 1-Wire, LIN protected identifiers,
a running SMBus PEC and LED waveforms. The [catalogue](docs/bench.md)
distinguishes complete transactions from field and byte primitives.

The [USB engine](src/usb.v) runs at 24 MHz. It decodes, checks and
answers a digital low-speed HID enumeration sequence with no SPI
intervention. The [Ethernet engine](src/ethernet.v) runs at 40 MHz.
It checks Manchester transitions, frame boundaries, CRC and a masked
field before queuing a stored reply. They share the digital port and
require an external front end. The [eight Witness experiments](docs/witness.md)
are separate waveform tests.

## Build and reproduce

Run `python3 tools/verify_archive.py` to check the selected physical bundle offline.

Use Python 3.11, Icarus Verilog, Verilator, Yosys, Make, OCaml and Node.
The assembler and model use the Python standard library. The pin-level tests and port capture step use cocotb.

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r test/requirements.txt
make check
make windows    # browser predictions against Verilog
make captures   # check all 12 stored pin traces against Icarus
make mutate     # 14 negative controls
make campaign   # extended peers and 367 single-site operator changes
make generic    # run pin tests on a Yosys netlist
make proof      # Yosys and Lean 4.19.0, selected by lean-toolchain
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
Use 24 MHz for the USB device and 40 MHz for Ethernet.
The [routed design](https://github.com/Unlighter/ASIC-/actions/runs/51913623466)
uses 46.80% of the core area. Worst setup and hold slack are +10.370 ns
and +0.105 ns. All eight pin-level tests passed on the routed netlist
and at each of three simulated delay corners. These are digital results.
No silicon or board measurements are available.

![Selected 8×4 GDS placement by cell family](docs/placement.svg)

This project targets the [Jane Street protocol emulator ASIC competition](https://blog.janestreet.com/protocol-emulator-asic-competition/).
See [design provenance and AI use](docs/verification.md#development-and-attribution).
Apache-2.0. See [LICENSE](LICENSE).
