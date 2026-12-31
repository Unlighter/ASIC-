# Signum《西格纳姆》— New protocols on the same silicon 

<p>
  <a href="https://github.com/Unlighter/Signum/actions/workflows/gds.yaml?query=branch%3Aexperiment%2F65mhz-local" title="65 MHz GDS, precheck and gate tests"><img src="https://github.com/Unlighter/Signum/actions/workflows/gds.yaml/badge.svg?branch=experiment%2F65mhz-local" alt="65 MHz GDS, precheck and gate tests"></a>
  <a href="https://github.com/Unlighter/Signum/actions/workflows/test.yml?query=branch%3Amain" title="Tests, formal proofs and gate replay on main"><img src="https://github.com/Unlighter/Signum/actions/workflows/test.yml/badge.svg?branch=main" alt="Tests, formal proofs and gate replay on main"></a>
  <a href="https://github.com/Unlighter/Signum/actions/workflows/fpga.yml?query=branch%3Amain" title="FPGA synthesis and routing at 50 MHz on ECP5"><img src="https://github.com/Unlighter/Signum/actions/workflows/fpga.yml/badge.svg?branch=main" alt="FPGA synthesis and routing at 50 MHz on ECP5"></a>
  <a href="https://github.com/Unlighter/Signum/actions/workflows/docs.yaml?query=branch%3Amain" title="Tiny Tapeout documentation"><img src="https://github.com/Unlighter/Signum/actions/workflows/docs.yaml/badge.svg?branch=main" alt="Tiny Tapeout documentation"></a>
  <a href="https://github.com/Unlighter/Signum/actions/workflows/limits.yml?query=branch%3Amain" title="65 MHz electrical limits"><img src="https://github.com/Unlighter/Signum/actions/workflows/limits.yml/badge.svg?branch=main" alt="65 MHz electrical limits"></a>
</p>

<a href="https://raw.githubusercontent.com/Unlighter/Signum/main/docs/signum-65mhz.svg" title="View the full-size illustration">
  <picture>
    <source media="(max-width: 560px)" srcset="docs/signum-65mhz.svg" width="134">
    <img align="left" src="docs/signum-65mhz.svg" width="222" alt="...Can I fix all 23 violations and still hit 65MHz?">
  </picture>
</a>

Signum is a protocol emulator ASIC you can reprogram after fabrication. Four independent processors control two pins each. In the [bridge demo](https://unlighter.github.io/Signum/map.html#bridge), they receive a command over UART, send it to an SPI device and forward the reply over both UART and I²C. You can load a new program over SPI for one processor while the other three keep running.

A project by [**Aditya Bhoj**](https://github.com/Unlighter) for [Jane Street’s open-source protocol emulator ASIC competition](https://blog.janestreet.com/protocol-emulator-asic-competition/). The design occupies 8 × 4 Tiny Tapeout tiles on IHP’s 130 nm process. **Signum has not yet been fabricated.** The results below come from simulation, formal proofs and post-layout analysis.

**[65 MHz build #23](https://github.com/Unlighter/Signum/actions/runs/52841619754) · [Source `af05833`](https://github.com/Unlighter/Signum/tree/af05833730e8fecdb517eb91329c4edd82a98581) · [Tiny Tapeout ZIP](evidence/65mhz-clean/tt_submission.zip)**

| 8 × 4 tiles · IHP SG13CMOS5L | Result |
|---|---|
| [Tiny Tapeout `ttihp27a`](https://github.com/Unlighter/Signum/blob/af05833730e8fecdb517eb91329c4edd82a98581/.github/workflows/gds.yaml) | GDS passed · [10/10 prechecks](evidence/65mhz-clean/precheck.xml) · [33/33 gate tests](evidence/65mhz-clean/gates.xml) |
| [Post-route timing](docs/65mhz.md#official-checks) | 65 MHz · worst setup +1.801 ns · worst hold +0.143 ns |
| [Electrical audit](https://github.com/Unlighter/Signum/actions/runs/52857172361) | Zero slew, fanout and capacitance violations at all three signoff corners |

[Explore the chip](https://unlighter.github.io/Signum/) · [Run four UARTs](https://unlighter.github.io/Signum/studio.html#21) · [Layer explorer](https://unlighter.github.io/Signum/stack.html) · [Zoomable map](https://unlighter.github.io/Signum/map.html) · [Offline map and studio](lab/Signum-Map.zip)

## Inside the 65 MHz layout

[![Signum rotates from its top face into an exploded view of the drawing layers, then folds back together](docs/signum-explode.webp)](https://unlighter.github.io/Signum/stack.html)

**[Rotate the die](https://unlighter.github.io/Signum/stack.html)** · [Start exploded](https://unlighter.github.io/Signum/stack.html#explode) · [Inspect the original in Tiny Tapeout](https://gds-viewer.tinytapeout.com/?model=https://unlighter.github.io/Signum/portrait65.oas&pdk=ihp-sg13cmos5l)

Select **Explode** to separate the stack. Choose **Only** beside a layer to isolate it, or zoom in to see individual shapes. The viewer reads the [routed layout from build #23](docs/65mhz.md) and offers 13 controls for cell boundaries, devices, contacts, wiring, supply rails and pins.

The gold emblem and lettering are display overlays. **[Original layout](https://unlighter.github.io/Signum/stack.html#original)** hides both and reveals the Metal2 artwork in the fabrication file. Colors and vertical spacing are illustrative.

<details>
<summary>Top view and a close-up of one inverter</summary>

### Four memories on one die

The die measures 1,724.16 × 710.64 µm. Look for two SRAMs along the upper edge and two along the lower edge. Each holds 256 instructions of 32 bits. The vertical stripes crossing the memory regions connect power and ground.

[![Top view of the Signum die with four memory blocks and the central display emblem](docs/signum-layout.png)](https://unlighter.github.io/Signum/stack.html#top)

### From a row of logic to one cell

The white outline marks one inverter. The right panel shows that same instance enlarged. Input **A** reaches the gate through a contact. Output **Y** connects the two transistor drains through Metal1.

[![Rows of placed cells beside an enlarged inverter showing active regions, gate polysilicon, contacts and Metal1](docs/signum-cells.svg)](https://unlighter.github.io/Signum/stack.html#logic)

[Zoom to the logic cells](https://unlighter.github.io/Signum/stack.html#logic) · [Inspect an SRAM](https://unlighter.github.io/Signum/stack.html#sram) · [Rebuild the views](site/README.md)

Cell geometry comes from the [IHP Open PDK](https://github.com/IHP-GmbH/IHP-Open-PDK), Apache 2.0.

</details>

## Signum architecture

[![Signum signal paths from host SPI and flash to four station SRAMs, the shared receiver and the output pins](docs/signum-map.svg)](https://unlighter.github.io/Signum/map.html#chip)

Select the diagram to follow a signal. Scroll or pinch to zoom, drag to pan and press **0** to reset. [Full-size SVG](docs/signum-map.svg) · [Startup](https://unlighter.github.io/Signum/map.html#boot) · [Inside a station](https://unlighter.github.io/Signum/map.html#station) · [Verification map](#what-passed)

Each station owns two pins and 256 words of 32-bit instruction SRAM, for 4 KiB across the chip. The stations pass bytes, timing markers and program updates around a ring, **A → B → C → D → A**. The optional receiver disables D’s output drivers. During flash boot, UO7, UO1 and UO2 carry chip select, clock and data. In host-only mode UO7 reports a bad frame.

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

## Run the bridge

The [interactive bridge](https://unlighter.github.io/Signum/map.html#bridge) uses a **50 MHz reference** for its UART, SPI and I²C timings. The [65 MHz example](https://unlighter.github.io/Signum/studio.html#21) runs four UARTs in parallel at 1.625 Mbaud.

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

The marker from B tells C **when** to sample. C reads the reply from the SPI target on UIO4. The target returns `C2 55 8E` for the UART requests `35 81 0F`.

1. Extract [Signum-Map.zip](lab/Signum-Map.zip) and open **Signum-Map.html** in Chromium. It works offline.
2. Choose **Run the bridge**. The studio runs the four programs with recorded target inputs and opens station D.
3. Look for **R5 = 02** and **R6 = 01**. Two I²C writes succeeded. The target rejected the middle address, and D recovered without a reset.

To try the [65 MHz program](examples/signum-uart65.json) offline, select **65 MHz · Four UART senders** in the studio and press **Run**. Each station sends two `0x55` characters at 40 clocks per bit. Select **Back to map** to trace a signal or inspect the verification results. The ZIP includes all five diagrams as standalone SVGs.

| Try another experiment | What to look for |
|---|---|
| [Flip an Ethernet bit](docs/architecture.md#ethernet-at-two-bits-per-clock) | Run **Ethernet · clean FCS**, then **Ethernet · injected error**. The first frame triggers a reply. A one-bit error suppresses it. |
| [Recover from a timeout](docs/isa.md#faults-and-replacement) | In **Recover from a timeout**, change station D’s delay from 55 to 12. Run again and compare A’s fault counter. |
| [Compile a different protocol](docs/architecture.md#compile-a-packet-pipeline) | Load a packet filter and change the input bytes. The 31 examples share one UART transport. |

## Follow a byte across three interfaces

The SPI target returns **0xC2**. Watch the same byte leave Signum on UART and I²C. All three plots share the cycle counter from one [gate-level bridge replay](signum/v2/gates.py) on the 50 MHz reference layout. One cycle lasts 20 ns.

**UART · UIO5** goes low for the start bit at cycle 10,075. Read the next eight bits from left to right, least significant first. The sequence `0 1 0 0 0 0 1 1` gives `0xC2`. The stop bit is high.

![UART TX returning 0xC2 at 115,200 baud](docs/traces/uart.svg)

<details>
<summary>See SPI, I²C, full-speed USB, low-speed USB and Ethernet</summary>

**SPI · mode 2.** UO2 goes high to select the target. Sample on the eight falling clock edges. Signum sends `0x35` on MOSI while the target returns `0xC2` on MISO.

![SPI select, clock, outgoing 0x35 and incoming 0xC2](docs/traces/spi.svg)

**I²C · address 0x52.** The target pulls SDA low to acknowledge both the address and `0xC2`. The long low interval on SCL shows the target stretching the clock. These are the resolved wire levels, including the pull-ups.

![I²C write to address 0x52 with two acknowledgements](docs/traces/i2c.svg)

**Full-speed USB · 12 Mbit/s.** At 48 MHz each bit takes four clocks. The reply carries `0xFF` in a DATA0 packet. The decoder checks the stuffed bit and CRC16. **Drive** shows when Signum owns the two wires.

![Full-speed USB DATA0 response including stuffed bits and end of packet](docs/traces/usb-full.svg)

**Low-speed USB · 1.5 Mbit/s.** At 24 MHz each bit takes sixteen clocks. This request gets a NAK handshake. Both lines go low during the end-of-packet sequence, then the transmitter releases them.

![Low-speed USB NAK handshake on D+ and D−](docs/traces/usb-low.svg)

**Ethernet · two bits per clock.** Compare the two TX enable traces. A valid frame triggers a 288-clock reply after a 57-clock gap. Flipping one bit in the request keeps the transmitter silent. The two lower traces show the valid reply on the digital interface to an external PHY.

![Two Ethernet replays with and without an injected error](docs/traces/ethernet.svg)

The USB and Ethernet examples exercise the [digital interface](docs/architecture.md) under controlled timing. The plots show functional gate simulation. External line drivers and analog behavior are outside these tests.

</details>

[Download four VCD recordings](docs/traces/Signum-traces.zip) · [How the plots are generated](site/waveforms.py) · [Recorded trace hashes](evidence/captures.json)

## What passed

[![Build 23 verification paths from the source and timing constraints to the routed netlist, layout and timing reports](docs/signum-checks.svg)](https://unlighter.github.io/Signum/map.html#checks)

[Inspect individual checks](https://unlighter.github.io/Signum/map.html#checks) · [Full-size SVG](docs/signum-checks.svg) · [Official reports](docs/65mhz.md) · [Artifact IDs](evidence/65mhz-clean/origin.json) · [Checksums](evidence/65mhz-clean/SHA256SUMS)

<details>
<summary>Verification arrows · build #23</summary>

```mermaid
flowchart LR
  rtl["Signum RTL<br/>af05833"] --> sim["RTL simulation<br/>Two SRAM models"]
  rtl --> proof["Formal checks<br/>Lean · Yosys SAT"]
  rtl --> flow["Tiny Tapeout<br/>ttihp27a · 65 MHz"]
  config["Physical constraints<br/>15.384 ns clock"] --> flow
  sim --> cases["33 pin tests<br/>per memory model"]
  flow --> net["Routed netlist"]
  net --> gates["33/33 gate tests"]
  net --> delay["Slow-corner replay<br/>802 samples match"]
  net --> buffers["5 buffers checked<br/>Logic matches #22"]
  flow --> route["GDS and OASIS"]
  route --> precheck["10/10 prechecks"]
  route --> layout["DRC and LVS<br/>0 errors"]
  route --> geometry["416 SRAM contacts<br/>36 supply trunks"]
  flow --> sta["Static timing<br/>Extracted parasitics"]
  sta --> timing["Setup and hold<br/>3/3 corners"]
  sta --> limits["Slew and fanout<br/>Capacitance<br/>0 violations"]
```

</details>

| Evidence | What it establishes |
|---|---|
| [33 external-pin cases](docs/qualification.md#what-the-tests-exercise) | The routed netlist passed all cases with no skips. Tests include flash fallback, interrupted updates, USB token replies, Ethernet FCS rejection and a Modbus retry after a corrupt request. |
| [Lean and SAT](docs/verification.md#proof-boundaries) | The processor proof checks 199 state bits and 139 output bits. Separate checks cover boot, CRC updates and selected station, receiver and ring properties. |
| [Repair comparison](docs/65mhz.md#how-the-layout-changed) | Five local buffers cleared the last slew violations. After reversing those five connections and removing outputless physical cells, the remaining netlist matches build #22 byte for byte. |
| [65 MHz timing replay](docs/65mhz.md#timing-cross-check) | All 802 sampled pin states matched. The reduced slow-corner model put 19 output transitions between 4.475 and 4.543 ns after launch. |
| [Physical layout](docs/65mhz.md#inspect-the-layout) | Both 3D exports reproduce 4,464,378 rectangles across four metal and three via layers. [Open in Tiny Tapeout](https://gds-viewer.tinytapeout.com/?model=https://raw.githubusercontent.com/Unlighter/Signum/main/evidence/65mhz-clean/Signum.oas&pdk=ihp-sg13cmos5l) or [download OASIS](evidence/65mhz-clean/Signum.oas). |

**Timing scope.** The official flow and a separate OpenROAD 26Q4 replay agree at the 0.75 ns transition limit. A [legacy OpenSTA 2.0.17 replay](evidence/65mhz-clean/legacy-slow.rpt) flags 19 slow-corner pins. The 65 MHz result is a static timing target. Silicon speed and board power remain unmeasured. USB and Ethernet use their own interface clocks and aligned digital inputs with suitable [external hardware](docs/info.md#external-hardware).

## Reproduce Signum

**Build #23 uses [`af05833730e8fecdb517eb91329c4edd82a98581`](https://github.com/Unlighter/Signum/tree/af05833730e8fecdb517eb91329c4edd82a98581).** This page on `main` hosts the reports and verification tools. The hardware files at the root of `main` preserve the 50 MHz v2.0.0 baseline for the earlier experiments. Use the pinned revision below to rebuild the 65 MHz chip. The [build history](docs/history.md) explains why older archives and the physical top cell retain their original names.

| Review task | Files |
|---|---|
| Inspect the physical build | [RTL](https://github.com/Unlighter/Signum/tree/af05833730e8fecdb517eb91329c4edd82a98581/src) · [Top module](https://github.com/Unlighter/Signum/blob/af05833730e8fecdb517eb91329c4edd82a98581/src/top.v) · [Pinout](https://github.com/Unlighter/Signum/blob/af05833730e8fecdb517eb91329c4edd82a98581/info.yaml) · [Placement and routing](https://github.com/Unlighter/Signum/blob/af05833730e8fecdb517eb91329c4edd82a98581/src/config.json) |
| Program the four stations | [Instruction set](docs/isa.md#pins-and-instructions) · [Assembler](signum/asm.py) · [Example programs](signum/examples) · [Programming guide](docs/architecture.md#program-the-chip) |
| Review verification | [Tests](https://github.com/Unlighter/Signum/tree/af05833730e8fecdb517eb91329c4edd82a98581/test) · [Method](docs/verification.md) · [Formal proof scope](docs/verification.md#proof-boundaries) · [Development and AI use](docs/verification.md#development-and-attribution) |

### Verify the archived result

From `main`, use Python 3.11 with gdstk 1.0.3 and NumPy. These checks read the archived build, validate the source and reports, and test that the checker rejects incorrect connections and timing failures.

```sh
python3 -m pip install gdstk==1.0.3 numpy
python3 bench/clean65.py
python3 bench/sta65.py
python3 bench/test_clean65.py
```

### Run the 65 MHz source

From a full clone, create a separate checkout so the results on `main` remain accessible. Install Make, Icarus Verilog and Python 3.11 first.

```sh
git worktree add --detach ../signum-65 af05833730e8fecdb517eb91329c4edd82a98581
cd ../signum-65
python3 -m pip install -r test/requirements.txt
make pins
make ihp
```

To repeat physical design in a fork, create a branch at this exact revision and run **Actions → gds → Run workflow** on that branch. See the [reproduction guide](docs/65mhz.md#reproduce-the-results) for delay replay, the separate electrical audit and 3D export.

The center of the tile includes a supplied character portrait on Metal2. Permission to use the artwork for submission and fabrication remains unconfirmed.

## What changed after the hardware freeze?

The [post-release experiments](docs/experiments.md) ran ten new wire formats on the frozen **50 MHz** chip and connected an unmodified Modbus client to the RTL. The [studio](https://unlighter.github.io/Signum/studio.html) includes all twelve examples. The same transmitter and Modbus cases are part of the 65 MHz gate suite.

[![Four simulated pin traces from the public draw](docs/drawn-pins.svg)](docs/experiments.md)

<details>
<summary>50 MHz baseline · bridge, proofs and earlier layouts</summary>

[Build #24](https://github.com/Unlighter/Signum/actions/runs/52931764200) rebuilt the 50 MHz design on `main`. It passed precheck and all 13 gate tests. See [build #23](docs/65mhz.md) for the 65 MHz results.

The [v2.0.0 build](https://github.com/Unlighter/Signum/actions/runs/52585947932) passed 13 original gate tests. A [later replay](evidence/qualification/50.xml) passed all 33 cases on that netlist. The studio matched RTL in all four SPI modes across 170,040 samples. The mode 2 bridge also matched all 27,040 samples on the routed baseline.

[Physical evidence](docs/architecture.md#archived-50-mhz-release) · [Original release](https://github.com/Unlighter/Signum/releases/tag/v2.0.0) · [60 MHz trials](docs/60mhz.md) · [Development history](docs/history.md)

</details>

Run `python3 tools/map/build.py` on `main` to regenerate the five diagrams and offline studio from this README and the archived results.

[Competition brief](https://blog.janestreet.com/protocol-emulator-asic-competition/) · [Development and attribution](docs/verification.md#development-and-attribution) · [Apache 2.0](LICENSE)
