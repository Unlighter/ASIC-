# Rivet

**Program the wires, check the request, and reply without a host.**

Rivet has two programmable architectures for an 8×4 Tiny Tapeout tile.
Pick a build before choosing a pinout or loading firmware.

| Build | Programs running together | Start here |
|---|---|---|
| [Weave 2](docs/weave2.md) | Four 256-word processors, dual-slot SPI flash startup and a programmable two-bit receiver | [Download the offline studio](https://raw.githubusercontent.com/Unlighter/ASIC-/main/lab/Weave.html) |
| [Weave](docs/weave.md) | Four 256-word processors with independent SRAMs and a byte ring | [50 MHz layout and reports](weave/Weave-CMOS5L.zip) |
| [Relay](docs/relay.md) | Two wire-timing lanes and one byte processor, with waveform matching, autonomous USB HID and Manchester Ethernet | [Root Tiny Tapeout project](info.yaml) |

**Try a fault in Weave 2.** Open the downloaded studio and run
**Ethernet · clean FCS**. Station A replies on UIO1:0. Run
**Ethernet · injected error**. This time B records the rejection and
A stays silent. The simulator executes logic extracted from the RTL.
The [guide](docs/weave2.md) covers USB IN firmware, timing schedules,
31 packet pipelines and the limits of each test.

[Weave 2 layout and reports](weave/v2/Weave2-CMOS5L.zip) · [50 MHz · 10 prechecks · 13 gate tests](https://github.com/Unlighter/ASIC-/actions/runs/52519401025) · [Four-station UART, SPI and I²C demo](docs/weave2.md#connect-uart-spi-and-i²c-in-one-image)

[![Routed Metal4 supply contacts at a Weave 2 SRAM](docs/weave2-sram.jpg)](docs/weave2.md#physical-evidence)

## Relay tools and evidence

[![Checks](https://github.com/Unlighter/ASIC-/actions/workflows/verify.yml/badge.svg)](https://github.com/Unlighter/ASIC-/actions/workflows/verify.yml)
[![UART](https://github.com/Unlighter/ASIC-/actions/workflows/parrot.yml/badge.svg)](https://github.com/Unlighter/ASIC-/actions/workflows/parrot.yml)

[Download the offline bench](https://raw.githubusercontent.com/Unlighter/ASIC-/main/lab/Rivet.html) · [Experiment guide](docs/witness.md) · [Physical results](docs/physical.md)

[GDS and reports](evidence/Rivet-CMOS5L.zip) · [10 prechecks](https://github.com/Unlighter/ASIC-/actions/runs/51951201238) · [Nine gate tests](https://github.com/Unlighter/ASIC-/actions/runs/51986784208) · [Three timed replays](https://github.com/Unlighter/ASIC-/actions/runs/51986784275)

[Relay programming](docs/relay.md) · [Protocol catalogue](docs/protocols.md) · [Architecture and ISA](docs/architecture.md) · [Board guide and firmware](docs/bench.md) · [Verification](docs/verification.md) · [Datasheet](docs/info.md)

[Explore the routed layers](lab/Die.html) · [Reach SRAM candidate](docs/reach.md) · [Compare builds](docs/physical.md#which-build)

## Change a bit and follow Relay’s reply

[Download the offline Ethernet inspector](https://raw.githubusercontent.com/Unlighter/ASIC-/main/lab/Frame.html).
Choose **Bad FCS** and **Recompute FCS**. Flip the low bit of byte 14
and repair the FCS again. The frame is intact, but the filter now rejects
it. The inspector evaluates the synthesized Ethernet block on every clock.
[Replay the same fault in Verilog](docs/workbench.md) or export VCD.

[Compile an overlapping byte recognizer](docs/workbench.md#handle-overlapping-requests)
and check it against the routed chip. The same guide covers two-slot startup
from an external FPGA, the text and MCP interfaces, and a full-die 3D export.

## Try the original Weave layout

[Weave](docs/weave.md) fits four independent 256-word processors and
four private SRAMs on a separate 8×4 layout. It closes at 50 MHz in the
[Tiny Tapeout flow](https://github.com/Unlighter/ASIC-/actions/runs/52228688615).
Its [layout and reports](weave/Weave-CMOS5L.zip) include ten passing
prechecks and eight passing functional gate tests.
Run a UART-to-SPI bridge, replace its transform without stopping the
receiver, or [read an I²C register](docs/weave.md#read-an-i²c-register-without-publishing-a-partial-response)
and prove that the program never drives either wire high.

The Tiny Tapeout entry point at the repository root selects [Relay](docs/physical.md).
Weave has its own pinout, instruction set and [build workflow](.github/workflows/weave-tile.yml).
The dedicated HID, Manchester and waveform recorder blocks belong to Relay.

## Put the released chip to a new test

Save [Field.html](lab/Field.html) locally. A malformed Manchester pair
raises an alarm. Choose **Next** to watch the same receiver recover.
Explore 47 pin sequences and the shortest inputs that distinguish changed
decoder rules. [The field guide](docs/field.md) shows how to compile
seven coding pairs and CRC checks from 1 to 32 bits, replace a lane via
UART with three loopback wires, and reproduce seeded timing faults.
These programs run on the original 40 MHz Relay design.

## Try three programs together

Open [Rivet.html](lab/Rivet.html) locally and select **Relay**. The UART
sends three records. Relay rejects one checksum and the SPI controller
sends **43 B2**. Change the middle check byte from 83 to 82 and press
**Run**. The new stream is **43 84 B2**. Choose **First SPI frame** to
check the bits, or **Pin traces → Relay · silent host** to inspect the
RTL recording.

![Relay program, processor registers and first SPI transfer](docs/bridge.png)

Try **hysteresis** for continuous output. Its [structured source](programs/hysteresis.rpy)
compiles to 16 words. Edit the thresholds in the browser and open
**Instructions & breakpoints** to inspect the generated assembly. The [sustained test](test/sustained.py)
drives 80 back-to-back UART bytes and observes 20 SPI writes without
a host drain. The [catalogue](docs/protocols.md) distinguishes complete
wire transfers, byte-level parsers, variants and individual fields
across 39 lane and 77 Relay images.

```sh
python3 tools/structured.py programs/hysteresis.rpy > sensor.rr
python3 tools/relay.py sensor.rr -o sensor.relay
```

## Run one device on two buses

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

The [verification record](docs/verification.md) includes 1,133,894
lane cycles, 3,052,185 Relay cycles, 3,226 waveform windows and
[external decodes](test/decode.py) of simulated pin activity. Two mutation
campaigns cover [367 lane and link edits](evidence/mutations.csv) and
[44 Relay edits](evidence/relay-mutations.csv), plus 14 targeted recorder
checks. [Lean checks every finite trace](docs/verification.md#relay-in-lean)
of the synthesized Relay processor against its instruction model.
Other checks include separate
queue and ownership proofs and a [stream invariant](formal/bridge.vh)
for the assembled bridge.

### Follow a lost USB acknowledgment

Choose **Pin traces** and select **USB · lost interrupt ACK**. The host
changes the report pins between polls. The waveform shows the device
repeating the original packet. Drag the cursors to measure the interval
or download the trace as VCD. These are samples from a passing RTL
simulation. All 14 windows can be regenerated with `make captures`.

![Two identical USB interrupt responses with a changing report input](docs/retry.png)

## Program a longer response

The separate [Reach build](docs/reach.md) puts four 256 × 32 SRAMs behind
one program counter. A [775-word calibration program](reach/dispatch.py)
checks UART records and forwards corrected readings over SPI. The same
processor can compute a USB report or decide which Ethernet frames
deserve a response. The [compiled rule](reach/even.rpy) takes at most
42 of 48 clocks on the registered FPGA design while polling.

Reach adds full-speed USB HID at 48 MHz and a 100 Mbit/s digital
Ethernet interface at 50 MHz. The [release layout](docs/physical.md)
uses Relay at 40 MHz. Each build has its own test commands and evidence.

## Inspect a real route

Save [Die.html](lab/Die.html) locally. Pick the clock pin, turn off
Metal4 and rotate the lower layers. All three views come from the
archived GDS. The vertical scale is adjustable for legibility.

[![Metal and via geometry around the clock pin](docs/interconnect.jpg)](lab/Die.html)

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

The [39 lane images](firmware/) include four SPI modes, UART transmit
and receive, I²C controller and target, 1-Wire, LIN protected identifiers,
a running SMBus PEC and LED waveforms. The [catalogue](docs/bench.md)
distinguishes complete transactions from field and byte primitives.

The [USB engine](src/usb.v) runs at 24 MHz. It decodes, checks and
answers a digital low-speed HID enumeration sequence with no SPI
intervention. The [Ethernet engine](src/ethernet.v) runs at 40 MHz.
It checks Manchester transitions, frame boundaries, CRC and a masked
field before queuing a stored reply. They share the digital port and
require an external front end. The [ten Witness experiments](docs/witness.md)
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
make bench      # also needs Chrome, builds single-file IDE and checks generated assets
make sustained  # three programs at the pins, no host drain
make bursts     # externally aligned USB FS and RMII examples
make decode     # independent pin decodes with sigrok-cli 0.7.2
make windows    # browser predictions against Verilog
make captures   # check all 14 stored pin traces against Icarus
make mutate     # 14 negative controls
make campaign   # extended peers and 411 single-site operator changes
make generic    # run pin tests on a Yosys netlist
make proof      # Yosys and Lean 4.19.0, selected by lean-toolchain
make processor  # complete Relay gate trace in Lean, Yosys 0.52
make formal     # SymbiYosys and ABC
make refinement # state transition, arbitrary records, USB bounds and synthesis
make equivalence # generic synthesis, retained encodings
make encoded    # generic synthesis with one-hot recoding, Yosys 0.52
make fpga       # Yosys and nextpnr-ecp5, feasibility only
```

The [verification workflow](.github/workflows/verify.yml) builds
`digital` with 65-byte and 128-byte images, the standalone HTML bench, trace data,
synthesis log, cocotb results and a waveform. [The Parrot job](.github/workflows/parrot.yml)
runs the separate UART oracle. See [verification](docs/verification.md)
for the proof boundaries and reproduction notes.

## Relay hardware target

Tiny Tapeout IHP SG13CMOS5L, 8×4 tiles, 40 MHz system clock.
The [physical workflow](.github/workflows/gds.yaml) runs hardening,
precheck and gate simulation. Match the clock to the selected firmware.
The original UART pair uses 25 MHz and the native pair uses 40 MHz.
Use 24 MHz for the USB device and 40 MHz for Ethernet.
The [routed design](https://github.com/Unlighter/ASIC-/actions/runs/51951201238)
uses 48.63% of the core area. Worst setup and hold slack are +10.577 ns
and +0.110 ns. All nine pin-level tests passed on the routed netlist
and at each of three simulated delay corners. These are digital results.
No silicon or board measurements are available.

![Selected 8×4 GDS placement by cell family](docs/placement.svg)

This project targets the [Jane Street protocol emulator ASIC competition](https://blog.janestreet.com/protocol-emulator-asic-competition/).
See [design provenance and AI use](docs/verification.md#development-and-attribution).
Apache-2.0. See [LICENSE](LICENSE).
