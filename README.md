# Signum《西格纳姆》— New protocols on the same silicon

<p>
  <a href="https://github.com/Unlighter/Signum/actions/workflows/gds.yaml?query=branch%3Amain" title="Tiny Tapeout build on main"><img src="https://github.com/Unlighter/Signum/actions/workflows/gds.yaml/badge.svg?branch=main" alt="Tiny Tapeout build on main"></a>
  <a href="https://github.com/Unlighter/Signum/actions/workflows/test.yml?query=branch%3Amain" title="Pin tests, peripheral checks and gate replay on main"><img src="https://github.com/Unlighter/Signum/actions/workflows/test.yml/badge.svg?branch=main" alt="Pin tests, peripheral checks and gate replay on main"></a>
  <a href="https://github.com/Unlighter/Signum/actions/workflows/lean.yml?query=branch%3Amain" title="Lean 4 proofs and Yosys SAT checks on main"><img src="https://github.com/Unlighter/Signum/actions/workflows/lean.yml/badge.svg?branch=main" alt="Lean 4 proofs and Yosys SAT checks on main"></a>
  <a href="https://github.com/Unlighter/Signum/actions/workflows/fpga.yml?query=branch%3Amain" title="FPGA synthesis and routing at 50 MHz on ECP5"><img src="https://github.com/Unlighter/Signum/actions/workflows/fpga.yml/badge.svg?branch=main" alt="FPGA synthesis and routing at 50 MHz on ECP5"></a>
  <a href="https://github.com/Unlighter/Signum/actions/workflows/docs.yaml?query=branch%3Amain" title="Tiny Tapeout documentation"><img src="https://github.com/Unlighter/Signum/actions/workflows/docs.yaml/badge.svg?branch=main" alt="Tiny Tapeout documentation"></a>
</p>

<a href="https://raw.githubusercontent.com/Unlighter/Signum/main/docs/signum-65mhz.svg" title="View the full-size illustration">
  <picture>
    <source media="(max-width: 560px)" srcset="docs/signum-65mhz.svg" width="134">
    <img align="left" src="docs/signum-65mhz.svg" width="222" alt="...Can I fix all 23 violations and still hit 65MHz?">
  </picture>
</a>

**Signum is a programmable protocol emulator.** In the first example, a computer sends `0x35` over UART. Signum forwards it to an SPI device, sends the reply (`0xC2`) back to the computer and writes a copy to an I²C device. You can [watch that exchange](https://unlighter.github.io/Signum/map.html#bridge) from the first bit to the last acknowledgement.

Four small processors called *stations* run the interface programs. Each has its own memory and controls two pins. To change one interface, stop its station and load a new program over SPI. The other three can keep running.

A project by [Aditya Bhoj](https://github.com/Unlighter) for [Jane Street’s protocol emulator ASIC competition](https://blog.janestreet.com/protocol-emulator-asic-competition/). The design fits in 8 × 4 Tiny Tapeout tiles on IHP’s 130 nm SG13CMOS5L process. **It has not been fabricated.** The results here come from simulation, formal verification and post-layout analysis.

<br clear="all">

<p align="center">
  <strong>
    <a href="https://github.com/Unlighter/Signum/releases/tag/v2.1.0">Signum&nbsp;v2.1.0</a>&nbsp;·
    <a href="#your-first-run">Run&nbsp;a&nbsp;program</a>&nbsp;·
    <a href="#how-the-stations-work-together">Architecture</a>&nbsp;·
    <a href="#from-request-to-reply">Waveforms</a>&nbsp;·
    <a href="#four-protocols-chosen-after-release">Protocol&nbsp;trial</a>&nbsp;·
    <a href="#what-the-checks-cover">Verification</a>&nbsp;·
    <a href="#frozen-layout">Frozen&nbsp;layout</a>&nbsp;·
    <a href="#power-estimate">Power</a>&nbsp;·
    <a href="#reproduce-signum">Local&nbsp;setup</a>&nbsp;·
    <a href="#where-to-start-in-the-source">Source&nbsp;guide</a>
  </strong>
</p>

## What Signum can do

| Question | Result |
|---|---|
| Can the chip keep four interfaces in step? | One command starts [four UART transmitters](#four-outputs-on-one-clock) together at 1.625 Mbaud each. |
| How much program space is available? | Each station has 256 instructions of 32 bits each, for 4 KiB of instruction memory in total. |
| Can the design handle an unfamiliar format? | Ten new transmit programs ran on the frozen 50 MHz release. The RTL and gate simulations matched across [65,124 samples](docs/experiments.md). |
| Did the 65 MHz layout pass? | [Tiny Tapeout build #28](https://github.com/Unlighter/Signum/actions/runs/53157859921) passed 33 gate tests and 10 prechecks. Setup and hold passed at all three timing corners. |

The illustration refers to [an earlier layout](docs/65mhz-a.md) where 23 pins switched too slowly. The [current layout](docs/signum65.md) meets the 65 MHz target with zero transition violations.

**Why do some examples use 50 MHz?** The original bridge and the UART tolerance test use a 50 MHz reference. Programs count clock cycles, so changing the clock also changes their wire rates.

## Your first run

Open the [bridge in the browser](https://unlighter.github.io/Signum/map.html#bridge) and choose **Run the bridge**. The studio loads all four programs and replays the recorded inputs from the other devices. No installation is required.

1. Look at station D. Register **R5** should read **02** and **R6** should read **01**.
2. The I²C target accepted the first and third writes. It rejected the middle address, so D ended that transaction and tried the next one without resetting.
3. Choose **Back to map** to follow the path between stations. Select any block for its signals and controls.

For offline use, extract [Signum-Map.zip](lab/Signum-Map.zip) and open **Signum-Map.html** in Chromium. The ZIP includes the studio and all five diagrams as standalone SVGs.

### Change one thing in the studio

The [program editor](https://unlighter.github.io/Signum/studio.html) lets you edit a station, run or step through its instructions and compare the pins. Try one of these experiments.

| Experiment | What to watch |
|---|---|
| [Flip an Ethernet bit](docs/architecture.md#ethernet-at-two-bits-per-clock) | Run **Ethernet · clean FCS**, then **Ethernet · injected error**. A valid frame triggers a reply. The corrupted frame leaves the transmitter silent. |
| [Change a timeout](docs/isa.md#faults-and-replacement) | In **Recover from a timeout**, shorten station D’s delay from 55 to 12. Compare A’s fault counter before and after. |
| [Write a packet filter](docs/architecture.md#compile-a-packet-pipeline) | Load a filter and change the input bytes. All [31 filter tests](evidence/routes.json) use the same UART transport. |

## How the stations work together

[![Signum signal paths from host SPI and flash to four station SRAMs, the shared receiver and the output pins](docs/signum-map.svg)](https://unlighter.github.io/Signum/map.html#chip)

[Open the zoomable map](https://unlighter.github.io/Signum/map.html#chip) · [Full-size SVG](docs/signum-map.svg) · [Startup](https://unlighter.github.io/Signum/map.html#boot) · [Station detail](https://unlighter.github.io/Signum/map.html#station) · [Verification](https://unlighter.github.io/Signum/map.html#checks)

The host loads instructions through SPI. On power-up, a flash chip can do that job instead. Once the programs start, the stations pass bytes and timing markers around a ring, **A → B → C → D → A**. Each station controls its own two bidirectional pins. When the shared receiver uses D’s pins, it disables D’s output drivers.

In the interactive view, scroll or pinch to zoom, drag to pan and press **0** to reset.

<details>
<summary>Architecture arrows · host, memory, receiver and pins</summary>

```mermaid
flowchart LR
  spi["UI0–2 · Host SPI"] --> frame["32-bit frame<br/>CRC-8 · UO7 flag"]
  frame --> reply["16-bit reply<br/>Next SPI frame"]
  reply --> miso["UO0 · MISO"]
  frame --> cmd["Command select<br/>8-bit op · 16-bit data"]
  flash["UI0 · Boot strap<br/>UI3 · Flash MISO"] --> loader["Flash loader<br/>2 × 32 KiB slots<br/>UO7 · UO1 · UO2"]
  loader --> cmd
  cmd --> a["Station A<br/>256 × 32 SRAM"]
  cmd --> b["Station B<br/>256 × 32 SRAM"]
  cmd --> c["Station C<br/>256 × 32 SRAM"]
  cmd --> d["Station D<br/>256 × 32 SRAM"]
  a <--> pa["UIO0–1"]
  b <--> pb["UIO2–3"]
  c <--> pc["UIO4–5"]
  d <--> pd["UIO6–7"]
  a ---> out["Markers and status<br/>UO1–6"]
  b ---> out
  c ---> out
  d ---> out
  cmd --> rx["Two-bit receiver<br/>Field · FCS · Table"]
  sym["UI7 · Valid<br/>UIO6–7 · Pair"] --> rx
  rx --> evt["Events A–D<br/>Table bit on UO4"]
```

</details>

<details>
<summary>Inside one station · program memory, mailboxes and fault handling</summary>

```mermaid
flowchart LR
  host["Host or flash<br/>Two 16-bit halves"] --> write["Write register<br/>Stopped only"]
  prev["Previous station"] -->|granted patch| write
  write --> mem["Private SRAM<br/>256 × 32 bits"]
  mem --> core["Instruction decode<br/>8 × 8-bit registers"]
  prev --> inbox["One-byte inbox<br/>Full / empty"]
  inbox --> core
  pins["Two local pads<br/>UI3–6 · UI7"] --> sample["Two input stages"]
  sample --> inputs["Input select<br/>Probe or event"]
  prev -->|marker| inputs
  inputs --> core
  core --> drive["Data and enables"]
  drive --> pads["Two local pads"]
  core <--> math["Byte ALU<br/>Shift · 32-bit CRC"]
  core --> trap["Timeout or fault<br/>Save cause and PC"]
  trap --> recover["Handler<br/>Recover or halt"]
  core --> link["Byte · Marker<br/>Patch · Handoff"]
  link --> peer["Next station"]
```

A station can patch its successor only when the host has granted a bounded upload and the successor is stopped. A full inbox blocks the sender. If a wait expires, the handler can recover without restarting the other three stations.

</details>

<details>
<summary>Startup · host programming, flash fallback and synchronous launch</summary>

```mermaid
flowchart LR
  reset["Reset release<br/>Sample UI0"] -->|high| primary["Flash slot 0<br/>0x0000"]
  primary --> check["Prepare stations<br/>CRC-8 and CRC-32"]
  check -->|reject| backup["Clear and retry<br/>Slot 1 · 0x8000"]
  backup -->|reject| manual["Clear stations<br/>Return to host"]
  check -->|valid| launch["Group launch · 0x40<br/>Check ready mask"]
  backup -->|valid| launch
  reset -->|low| upload["Host SPI<br/>Load stopped stations"]
  upload --> launch
  launch -->|ready| run["Start selected<br/>stations together"]
```

Both flash slots use the same checks. The loader streams writes into stopped stations and withholds launch until the final checksum matches. See the [boot procedure](docs/architecture.md#start-without-a-host) for the wiring and image format.

</details>

### Three decisions behind the design

**Send timing separately from data.** A byte in a mailbox tells the next station what to send. A marker tells it when to sample. In the bridge, B generates the SPI clock while C reads the return wire. [Follow the two signals](docs/architecture.md#connect-uart-spi-and-ic-in-one-image).

**Keep a failed update local.** A station can write instructions to its neighbor only within a host-approved range and while that neighbor is stopped. A partial instruction blocks launch. At startup, the loader checks the primary flash image and falls back to a second slot if validation fails. [Read the boot sequence](docs/architecture.md#start-without-a-host).

**Check the frame before replying.** The shared receiver takes two input bits per clock. It can compare a field and check the frame checksum before releasing an event to a station. A matching address alone cannot trigger the Ethernet reply in this example. [Inspect the receiver](docs/architecture.md#configure-the-receiver).

## Four outputs on one clock

Select [**65 MHz · Four UART senders**](https://unlighter.github.io/Signum/studio.html#21). Each station sends `0x55` twice. Every bit lasts 40 clocks, so the nominal rate is 65 MHz ÷ 40 = **1.625 Mbaud**. One SPI command launches all four stations.

![Surfer showing simultaneous UART outputs on four pins, the first driver enable and program counter](docs/scope/uart65.png)

The first four rows show the output pins in Surfer. Their edges line up. **OE_A** goes high when station A takes control of its pin. **PC_A** shows the next instruction address while a delay counts down. This capture comes from RTL simulation.

[Open it on your laptop](docs/laptop.md) · [Download the waveform](docs/traces/uart65.vcd) · [Read the program](examples/signum-uart65.json)

## From request to reply

```mermaid
flowchart LR
  serial["UART · UIO0<br/>115,200 baud"] --> a["A · UART RX<br/>Check 8N1"]
  a -->|mailbox| b["B · SPI TX<br/>2.5 MHz"]
  b --> target["SPI target · Mode 2<br/>MOSI · UIO2<br/>SCK · UIO3<br/>Select · UO2"]
  target -->|UIO4| c["C · SPI RX<br/>Read MISO"]
  b -->|marker| c
  c --> tx["UART TX · UIO5<br/>C2 · 55 · 8E"]
  c -->|mailbox| d["D · I²C write<br/>0x52 · 400 kHz"]
  d <--> bus["SDA / SCL · UIO6–7<br/>ACK · NACK · ACK"]
```

In the [50 MHz bridge recording](examples/signum-bridge.json), the host sends `35 81 0F` in hexadecimal. The SPI target replies with `C2 55 8E`. The pictures below follow the first reply, **0xC2**, across the three interfaces.

Each pair shows the same signals in two ways. **Surfer** displays the recorded waveform in picoseconds (ps). The **annotated plot** labels the decoded fields above the wire levels and counts clock cycles. In this recording, one clock lasts 20 ns.

### 1. Read both directions of the SPI exchange

The clock idles high. Read MOSI and MISO on the eight falling edges while SELECT is high. The outgoing bits form `0x35` and the incoming bits form `0xC2`.

![SPI mode 2 in Surfer with eight falling edges during the selected interval](docs/scope/spi.png)

![SPI select, clock, outgoing 0x35 and incoming 0xC2](docs/traces/spi.svg)

### 2. Find the same byte on the UART pin

At cycle 10,075 (201,500,000 ps in Surfer), the start bit pulls UIO5 low. The first data bit is also zero, so those two intervals look like a single low pulse. Read the eight data bits from left to right, least significant bit first. The sequence `0 1 0 0 0 0 1 1` gives `0xC2`.

![UART output in Surfer](docs/scope/uart.png)

![UART TX returning 0xC2 at 115,200 baud](docs/traces/uart.svg)

<details>
<summary>3. Check the I²C address and the two acknowledgements</summary>

Station D writes `0xC2` to address `0x52`. The target pulls SDA low after the address and again after the data. The long low interval on SCL shows the target stretching the clock. The plots include the effect of the pull-ups.

![SCL and SDA in Surfer](docs/scope/i2c.png)

![I²C write to address 0x52 with two acknowledgements](docs/traces/i2c.svg)

</details>

<details>
<summary>Compare two USB replies and a rejected Ethernet frame</summary>

**Full-speed USB** runs at 12 Mbit/s with four 48 MHz clocks per bit. The DATA0 packet carries `0xFF`. The decoder checks the stuffed bit and CRC16. DRIVE falls when Signum releases the wires.

![Full-speed USB in Surfer](docs/scope/usb-full.png)

![Full-speed USB DATA0 response including stuffed bits and end of packet](docs/traces/usb-full.svg)

**Low-speed USB** runs at 1.5 Mbit/s with sixteen 24 MHz clocks per bit. This request receives a NAK. Both wires go low at the end of the packet.

![Low-speed USB in Surfer](docs/scope/usb-low.png)

![Low-speed USB NAK handshake on D+ and D−](docs/traces/usb-low.svg)

**Ethernet** uses two bits per 50 MHz clock. A valid frame produces a 288-clock reply after a 57-clock gap. Flip one bit in the request and the transmit enable stays low. The lower two rows show the reply on the digital interface to the external PHY.

![Two Ethernet runs in Surfer](docs/scope/ethernet.png)

![Two Ethernet replays with and without an injected error](docs/traces/ethernet.svg)

These tests cover the digital interfaces under controlled timing. Physical links require [external hardware](docs/info.md#external-hardware).

</details>

[Open the signals in Surfer](docs/laptop.md#open-a-waveform-in-surfer) · [Download the four gate recordings](docs/traces/Signum-traces.zip) · [Plot generator](site/waveforms.py) · [Capture hashes](evidence/captures.json)

## Four protocols chosen after release

I wanted to see how well the instruction set would handle a format chosen after the hardware was fixed. I published the [selection rules](docs/trial.md) before a public randomness round. The [draw](bench/draw.py) chose four of ten candidate formats and supplied the data bytes.

[![Four simulated pin traces from the public draw](docs/drawn-pins.svg)](docs/experiments.md)

Sigrok recovered a stereo sample from I²S, an RGB value of `#1db2c7` from WS281x, a signal strength of 126 from Qi and the byte `0xFC` from PS/2. A separate [observer](bench/observe.py) checked the timing and payload.

I then ran the six remaining formats. Across all ten programs, the [RTL and gate traces](evidence/trial.json) agreed on **65,124 samples**, including the output enables. The tests exercise specific transmissions on the frozen 50 MHz design. They do not establish complete protocol support. The current 65 MHz [gate suite](docs/qualification.md) also includes all ten transmitters.

[Repeat the draw](docs/experiments.md#a-public-draw-then-ten-transmitters) · [Explore the recorded pin levels](https://unlighter.github.io/Signum/#waveforms)

## What the checks cover

### How much timing error can a UART tolerate?

The receiver expects 40 clocks per bit. I varied the sender’s period from 36 to 44 clocks and changed the length of the first bit by up to 22 clocks in either direction. The next frame starts as soon as the stop bit ends. This catches late samples that would otherwise fall on an idle line.

![UART receive sweep with 188 accepted cases in orange, 217 rejected cases in white and a black dot at the nominal setting](docs/uart-margin.svg)

Orange cells mark accepted frames. White cells mark rejections. The black dot marks the expected timing. Read across the **40 clk** row. The receiver accepted a start bit shortened by 19 clocks or lengthened by 20. One clock further in either direction caused rejection. RTL and gate simulation agreed on all 405 cases. The result applies to this character, phase and 50 MHz clock.

[Move the timing sliders](https://unlighter.github.io/Signum/#margin) · [Raw measurements](evidence/margin.json) · [Lean sampling proof](formal/Aperture.lean)

### What happens when a request goes wrong?

A [Modbus RTU client](docs/experiments.md#ask-a-live-modbus-client) sends a request with a damaged checksum. Signum stays silent. The client then retries with a valid checksum and reads `0xB76E` at address `0x1234`. The test checks both the rejection and the recovery.

### Which results belong to the current chip?

| Check | What the result establishes |
|---|---|
| [33 gate tests](evidence/signum65/gates.xml) | All 33 passed with no skips. The [test inventory](docs/qualification.md) explains the flash, link, timing and recovery cases. The same cases run on RTL with two memory models. |
| [10 layout prechecks](evidence/signum65/precheck.xml) | All 10 passed. The physical design flow also reported zero routing, antenna, KLayout design rule and layout-versus-schematic errors. |
| [Processor and peripheral proofs](docs/verification.md#proof-boundaries) | The Lean processor comparison covers 199 state bits and 139 output bits. Separate checks cover startup, CRC updates and selected station, receiver and ring behavior. The proofs exclude physical timing and whole-chip behavior. |
| [Post-route timing](docs/signum65.md) | At a 15.384 ns clock period, the smallest setup margin was **+1.299 ns** and the smallest hold margin was **+0.128 ns**. All three corners had zero slew, fanout and capacitance violations. |

[![Build 28 verification paths from the source and timing constraints to the routed netlist, layout and timing reports](docs/signum-checks.svg)](https://unlighter.github.io/Signum/map.html#checks)

[Inspect individual checks](https://unlighter.github.io/Signum/map.html#checks) · [Full-size SVG](docs/signum-checks.svg) · [Official reports](docs/signum65.md) · [Artifact IDs](evidence/signum65/origin.json) · [Checksums](evidence/signum65/SHA256SUMS)

<details>
<summary>Verification arrows · build #28</summary>

```mermaid
flowchart LR
  rtl["Signum RTL<br/>46fd527"] --> sim["RTL simulation<br/>Two SRAM models"]
  rtl --> proof["Formal checks<br/>Lean · Yosys SAT"]
  rtl --> flow["Tiny Tapeout<br/>ttihp27a · 65 MHz"]
  config["Physical constraints<br/>15.384 ns clock"] --> flow
  sim --> cases["33 pin tests<br/>per memory model"]
  flow --> net["Routed netlist"]
  net --> gates["33/33 gate tests"]
  net --> uart["Four UARTs<br/>1 Mbaud each"]
  net --> retry["Modbus recovery<br/>Bad CRC then retry"]
  flow --> route["GDS and OASIS"]
  route --> precheck["10/10 prechecks"]
  route --> layout["DRC and LVS<br/>0 errors"]
  route --> geometry["416 SRAM contacts<br/>36 supply trunks"]
  flow --> sta["Static timing<br/>Extracted parasitics"]
  sta --> timing["Setup and hold<br/>3/3 corners"]
  sta --> limits["Slew and fanout<br/>Capacitance<br/>0 violations"]
```

</details>

## Frozen layout

This is the **65 MHz layout in [Signum v2.1.0](https://github.com/Unlighter/Signum/releases/tag/v2.1.0)**. Each rectangle marks the position of a cell or a memory in the final GDS. The four cyan blocks are the station memories. A and B sit along the bottom edge, C and D along the top.

[![Signum build 28 placement by cell type. Four turquoise SRAMs surround clusters of pink registers, violet logic, orange buffers and yellow delay cells.](docs/placement-65.png)](docs/placement-65.png)

The [placement script](tools/placement.py) reads **90,167 top-level instances** from the GDS. Pink marks the 2,035 flip-flops. Orange marks buffers and yellow marks delay cells. Dark blue includes fillers, decoupling capacitors and antenna cells. The fine stripes inside each SRAM show its Metal 4 geometry.

[Full-size placement](docs/placement-65.png) · [Recreate the map](docs/laptop.md#plot-the-frozen-layouts) · [65 MHz build record](docs/signum65.md)

<details>
<summary>Compare the original 50 MHz layout frozen for the protocol trial</summary>

The [protocol trial](docs/trial.md) used the hardware in [v2.0.0](https://github.com/Unlighter/Signum/releases/tag/v2.0.0). This second map comes from [that build’s GDS](evidence/Signum-CMOS5L.zip). Both layouts place the four SRAMs in the same locations. The 50 MHz layout contains 6,045 buffers, compared with 9,762 in the 65 MHz layout.

[![The original Signum 50 MHz layout colored by cell type, with 90,534 top-level instances](docs/placement-50.png)](docs/placement-50.png)

</details>

## The routed chip

[Build #28](https://github.com/Unlighter/Signum/actions/runs/53157859921) occupies **1,724.16 × 710.64 µm**. The four rectangular blocks near the top and bottom edges are the instruction memories. The wiring between them connects the stations. The long vertical stripes distribute power.

[![KLayout view of Signum’s four metal levels and three via levels](docs/klayout/routing.png)](docs/klayout/routing.png)

The placement map groups cells by function. This KLayout view shows the wiring between them, with violet and blue distinguishing the metal layers. There is no decorative artwork in the current chip.

<details>
<summary>See the same layout in grayscale</summary>

The grayscale view makes the memory blocks and supply stripes easier to pick out. Both pictures come from the [same OASIS file](evidence/signum65/Signum.oas) with the same crop and magnification.

[![Signum at 65 MHz, showing four memory blocks and the wiring between them](docs/signum-layout.png)](evidence/signum65/Signum.oas)

</details>

[Explore the layers](https://unlighter.github.io/Signum/stack.html) · [Open in Tiny Tapeout](https://gds-viewer.tinytapeout.com/?model=https://raw.githubusercontent.com/Unlighter/Signum/main/evidence/signum65/Signum.oas&pdk=ihp-sg13cmos5l) · [Download OASIS](evidence/signum65/Signum.oas) · [Open in KLayout](docs/laptop.md#open-the-chip-in-klayout)

### From a row of cells to one gate

Zoom in and the repeated rows resolve into individual logic gates. The left image shows a 30 × 17 µm region of the chip. The right image isolates a two-input XOR from that region. Its output is high when the inputs differ.

<p>
  <a href="docs/klayout/rows.png"><img src="docs/klayout/rows.png" width="62%" alt="Rows of placed standard cells near the center of the die"></a>
  <a href="docs/klayout/xor.png"><img src="docs/klayout/xor.png" width="35%" alt="The corresponding IHP two-input XOR cell"></a>
</p>

[Display these layers and export the pictures](docs/laptop.md#export-the-four-pictures) · [IHP Open PDK](https://github.com/IHP-GmbH/IHP-Open-PDK) · [Apache 2.0](LICENSE)

### Power estimate

The [build #28 archive](evidence/signum65/tt_submission.zip) gives a [power estimate](docs/signum65.md#power-at-65-mhz) of **17.16 mW**. Its `tt_submission/stats/metrics.csv` lists 14.49 mW of internal power, 2.63 mW of switching power and 0.04 mW of leakage. Actual consumption will depend on the programs and operating conditions. Measuring board power will require a fabricated chip.

The [50 MHz activity study](docs/experiments.md#power-and-activity) separately counts transitions as more UART transmitters start. It uses a different route and a different workload.

## Reproduce Signum

### Test the current design

Use Python 3.11, Make and Icarus Verilog. Run these commands in a fresh terminal to check all 33 pin cases with both memory models.

```sh
git clone https://github.com/Unlighter/Signum.git
cd Signum
python3 -m pip install -r test/requirements.txt
make pins
make ihp
```

### Check the figures offline

With just Python and Make, run `make figures` to compare the six annotated waveforms with the downloadable VCD files and all 405 cells in the UART plot with the measured results. The [laptop guide](docs/laptop.md) shows how to open the captures in Surfer and the layout in KLayout.

### Verify the published layout

From the repository root, check the build inputs, tests, SRAM power connections and electrical limits against the archived reports.

```sh
python3 -m pip install gdstk==1.0.3 numpy
python3 bench/plain65.py --strict
```

To repeat physical design, run the **gds** workflow in a fork at [the exact build revision](https://github.com/Unlighter/Signum/tree/46fd5279043b873681b698202bb6ca679c4341af). The workflow uses Tiny Tapeout’s `ttihp27a` actions for hardening, precheck and gate simulation.

[Download the complete build](evidence/signum65/tt_submission.zip) · [Run the formal checks](docs/verification.md#reproduce-the-tests) · [Rebuild the map](tools/map/build.py)

## Where to start in the source

| Topics | Start here |
|---|---|
| Understand the chip and its pins | [Top module](src/top.v) · [Pin assignments](info.yaml) · [Wiring guide](docs/info.md) |
| Write a station program | [Instruction set](docs/isa.md#pins-and-instructions) · [Assembler](signum/asm.py) · [Examples](signum/examples) |
| Build a protocol bridge | [Station programs](examples/signum-bridge.json) · [Bridge generator](signum/v2/serial_bridge.py) · [Filters](programs) |
| Boot without a host | [Flash configuration](docs/architecture.md#start-without-a-host) · [Image builder](boot/slots.py) |
| Inspect or regenerate the graphics | [Laptop guide](docs/laptop.md) · [KLayout presets](docs/klayout) · [Site build](site/README.md) |
| Check a claim | [Test cases](test/qualification.py) · [Formal models](formal) · [Reports](evidence/signum65) · [Experiments](bench) |
| Compare earlier versions | [Build history](docs/history.md) · [50 MHz release](https://github.com/Unlighter/Signum/releases/tag/v2.0.0) · [60 MHz trials](docs/60mhz.md) |

<details>
<summary>Directory guide and files at the repository root</summary>

| Path | What you’ll find |
|---|---|
| [src](src) · [info.yaml](info.yaml) | Hardware, placement constraints, clock target and Tiny Tapeout pin assignments |
| [signum](signum) · [boot](boot) | Station assembler, SPI commands and flash image builder |
| [examples](examples) · [programs](programs) · [profiles](profiles) | Studio projects, byte filters and record definitions |
| [firmware](firmware) | Programs for the earlier two-lane prototype |
| [test](test) · [bench](bench) | Pin tests, independent decoders, timing sweeps and layout checks |
| [formal](formal) · [lean-toolchain](lean-toolchain) | Processor and peripheral proofs and the pinned Lean version |
| [fpga](fpga) | ECP5 placement and routing experiment at 50 MHz |
| [evidence](evidence) · [docs](docs) | Build records, simulation results, diagrams and technical guides |
| [lab](lab) · [site](site) | Offline editor, interactive map and website source |
| [tools](tools) · [Makefile](Makefile) | Waveform and layout utilities, build commands and test targets |
| [.github](.github/workflows) | Automated builds, regression tests and publishing workflows |
| [.gitattributes](.gitattributes) · [.gitignore](.gitignore) | File handling rules and local outputs excluded from version control |
| [README.md](README.md) · [LICENSE](LICENSE) | Project overview and Apache 2.0 terms |

</details>

<details>
<summary>Earlier 65 MHz build #23 · timing repairs and inverter close-up</summary>

This earlier route included an artwork block. Its five timing repairs and the margins below belong to that layout.

[![An inverter in a row of standard cells from build 23](docs/signum-cells.svg)](docs/signum-cells.svg)

| Evidence | What it establishes |
|---|---|
| [33 external-pin cases](docs/qualification.md#what-the-tests-exercise) | The routed netlist passed all cases with no skips. Tests include flash fallback, interrupted updates, USB token replies, Ethernet FCS rejection and a Modbus retry after a corrupt request. |
| [Lean and SAT](docs/verification.md#proof-boundaries) | The processor proof checks 199 state bits and 139 output bits. Separate checks cover boot, CRC updates and selected station, receiver and ring properties. |
| [Repair comparison](docs/65mhz.md#how-the-layout-changed) | Five local buffers cleared the last slew violations. After reversing those five connections and removing outputless physical cells, the remaining netlist matches build #22 byte for byte. |
| [65 MHz timing replay](docs/65mhz.md#timing-cross-check) | All 802 sampled pin states matched. The reduced slow-corner model put 19 output transitions between 4.475 and 4.543 ns after launch. |
| [Physical layout](docs/65mhz.md#inspect-the-layout) | Both 3D exports reproduce 4,464,378 rectangles across four metal and three via layers. [Open in Tiny Tapeout](https://gds-viewer.tinytapeout.com/?model=https://raw.githubusercontent.com/Unlighter/Signum/main/evidence/65mhz-clean/Signum.oas&pdk=ihp-sg13cmos5l) or [download OASIS](evidence/65mhz-clean/Signum.oas). |

**Timing scope.** The official flow and a separate OpenROAD 26Q4 replay agree at the 0.75 ns transition limit. A [legacy OpenSTA 2.0.17 replay](evidence/65mhz-clean/legacy-slow.rpt) flags 19 slow-corner pins. The 65 MHz result is a static timing target. Silicon speed and board power remain unmeasured. USB and Ethernet use their own interface clocks and aligned digital inputs with suitable [external hardware](docs/info.md#external-hardware).

</details>

<details>
<summary>50 MHz baseline · bridge, proofs and earlier layouts</summary>

[Build #24](https://github.com/Unlighter/Signum/actions/runs/52931764200) rebuilt the 50 MHz design on `main`. It passed precheck and all 13 gate tests.

The [v2.0.0 build](https://github.com/Unlighter/Signum/actions/runs/52585947932) passed 13 original gate tests. A [later replay](evidence/qualification/50.xml) passed all 33 cases on that netlist. The studio matched RTL in all four SPI modes across 170,040 samples. The mode 2 bridge also matched all 27,040 samples on the routed baseline.

[Physical evidence](docs/architecture.md#archived-50-mhz-release) · [Original release](https://github.com/Unlighter/Signum/releases/tag/v2.0.0) · [60 MHz trials](docs/60mhz.md) · [Development history](docs/history.md)

</details>

[Competition brief](https://blog.janestreet.com/protocol-emulator-asic-competition/) · [Development and attribution](docs/verification.md#development-and-attribution) · [Apache 2.0](LICENSE)
