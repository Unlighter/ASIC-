# Rivet Weave 2

A reprogrammable protocol emulator for [Jane Street’s ASIC competition](https://blog.janestreet.com/protocol-emulator-asic-competition/). Four processors can receive a UART command, exchange a byte over SPI and forward the reply over both UART and I²C. Change the programs over SPI or boot them from external flash.

**[Project site](https://unlighter.github.io/ASIC-/)** · [Run the demo](#run-the-bridge) · [Interactive map and studio (ZIP)](https://raw.githubusercontent.com/Unlighter/ASIC-/main/lab/Rivet-Map.zip) · [50 MHz release in 3D](https://gds-viewer.tinytapeout.com/?model=https://raw.githubusercontent.com/Unlighter/ASIC-/930d10a3b00e227b273222c3a7b5cf381e70b85b/evidence/Weave2.oas&pdk=ihp-sg13cmos5l) · [Full-size SVG](docs/weave2-map.svg) · [Programming guide](docs/weave2.md) · [Build results](#what-passed)

**[65 MHz portrait · build #23](docs/65mhz.md)** · [Rotate the die](https://unlighter.github.io/ASIC-/portrait65.html) · [Tiny Tapeout 3D](https://gds-viewer.tinytapeout.com/?model=https://raw.githubusercontent.com/Unlighter/ASIC-/main/evidence/65mhz-clean/Weave2.oas&pdk=ihp-sg13cmos5l) · [Exact source](https://github.com/Unlighter/ASIC-/tree/af05833730e8fecdb517eb91329c4edd82a98581) · [Official run](https://github.com/Unlighter/ASIC-/actions/runs/52841619754) · [Build ZIP](evidence/65mhz-clean/tt_submission.zip)

Tiny Tapeout reports **zero slew, fanout and capacitance violations** at all three corners under the 0.75 ns transition limit. Worst setup and hold margins are +1.801 ns and +0.143 ns. All [33 gate tests](evidence/65mhz-clean/gates.xml), [10 prechecks](evidence/65mhz-clean/precheck.xml) and the [electrical audit](https://github.com/Unlighter/ASIC-/actions/runs/52856630749) passed. The [timing cross-check](docs/65mhz.md#timing-cross-check) includes a separate OpenSTA 2.0.17 replay that flags 19 slow-corner pins.

The [expanded tests](docs/qualification.md) also passed in local replays on the [50 MHz release](evidence/qualification/50.xml) and [60 MHz portrait](docs/60mhz.md). [Explore the 60 MHz artwork](https://unlighter.github.io/ASIC-/portrait.html) or [run four UART transmitters at 1.625 Mbaud](https://unlighter.github.io/ASIC-/studio.html#21).

The [root project](info.yaml) preserves the v2.0.0 hardware for the post-release experiments. It builds `tt_um_unlighter_weave2` at 50 MHz on an 8 × 4 IHP SG13CMOS5L tile. The [GDS workflow](.github/workflows/gds.yaml) reads [src/](src) directly and runs precheck and gate simulation.

| For reviewers | Start here |
|---|---|
| Chip and pins | [Top module](src/top.v) · [Pinout](docs/info.md) · [Instruction set](docs/weave.md#pins-and-instructions) |
| Program a station | [Assembler](weave/asm.py) · [Four-station programs](weave/examples) · [Packet filters](examples/filters) |
| Check the results | [Verification](docs/verification.md) · [Formal models](formal) · [Layout and reports](evidence/Weave2-CMOS5L.zip) · [Checksums](evidence/receipt.json) |

[Program the chip online](https://unlighter.github.io/ASIC-/studio.html) · [Rotate the die](https://unlighter.github.io/ASIC-/layout.html) · [Explore ten waveforms](https://unlighter.github.io/ASIC-/#waveforms) · [Inspect the experimental artwork](https://unlighter.github.io/ASIC-/#portrait)

## What changed after the hardware freeze?

The [post-release experiments](docs/experiments.md) run ten new wire formats on the same chip and ask an unmodified Modbus client to read a register. The studio includes all twelve new examples. The experiments compare RTL, the released gate netlist and decoded pin traffic.

[![Four simulated pin traces from the public draw](docs/drawn-pins.svg)](docs/experiments.md)

## Weave 2 architecture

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

Each station owns two pins and a 256-word instruction SRAM. The stations pass bytes, timing markers and program updates around a ring, **A → B → C → D → A**. The optional receiver disables D’s output drivers. During flash boot, UO7, UO1 and UO2 carry chip select, clock and data. In host-only mode UO7 reports a bad frame.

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

Both flash slots use the same checks. The loader streams writes into stopped stations and withholds launch until the final checksum matches. See the [boot procedure](docs/weave2.md#start-without-a-host) for the wiring and image format.

</details>

## Run the bridge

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

1. Extract [Rivet-Map.zip](lab/Rivet-Map.zip) and open **Rivet-Map.html** in Chromium. It works offline.
2. Choose **Run the bridge**. The studio runs the four programs with recorded target inputs and opens station D.
3. Look for **R5 = 02** and **R6 = 01**. Two I²C writes succeeded. The target rejected the middle address, and D recovered without a reset.

Select **Back to map** and pick any block to trace its connections. Drag to pan, scroll or pinch to zoom and press **0** to reset. In **Verification**, select a result to see the individual tests or timing margins. The ZIP includes all five diagrams as standalone SVGs.

| Try another experiment | What to look for |
|---|---|
| [Flip an Ethernet bit](docs/weave2.md#ethernet-at-two-bits-per-clock) | Run **Ethernet · clean FCS**, then **Ethernet · injected error**. The first frame triggers a reply. A one-bit error suppresses it. |
| [Recover from a timeout](docs/weave.md#faults-and-replacement) | In **Recover from a timeout**, change station D’s delay from 55 to 12. Run again and compare A’s fault counter. |
| [Compile a different protocol](docs/weave2.md#compile-a-packet-pipeline) | Load a packet filter and change the input bytes. The 31 examples share one UART transport. |

## What passed

The diagram and table below cover the **50 MHz Weave 2 release** on an 8 × 4 IHP SG13CMOS5L tile. The [Tiny Tapeout build from the repository root](https://github.com/Unlighter/ASIC-/actions/runs/52585947932) used the standard `ttihp27a` flow.

```mermaid
flowchart LR
  rtl["Weave 2 RTL"] --> proof["Lean and Yosys SAT"]
  rtl --> tb["Live bridge simulation"]
  tb --> compare["Mode 2 pin comparison<br/>27,040 samples match"]
  studio["Browser studio"] --> compare
  rtl --> flow["Tiny Tapeout<br/>ttihp27a · 50 MHz"]
  flow --> net["Routed netlist"]
  net --> compare
  net --> gates["13/13 gate tests"]
  flow --> route["GDS and reports"]
  route --> precheck["10/10 prechecks"]
  route --> layout["DRC and LVS<br/>0 errors"]
  route --> timing["Setup and hold<br/>3/3 corners"]
```

| Check | Result | Evidence |
|---|---|---|
| Layout | Zero routing, KLayout DRC, LVS and antenna errors | [GDS and reports](evidence/Weave2-CMOS5L.zip) |
| Timing at 50 MHz | Worst setup +2.941 ns and hold +0.226 ns across three corners | [Timing table](docs/weave2.md#physical-evidence) |
| Tiny Tapeout | 10/10 prechecks and 13/13 functional gate tests | [Precheck](https://github.com/Unlighter/ASIC-/actions/runs/52585947932/job/162760735726) · [Gate simulation](https://github.com/Unlighter/ASIC-/actions/runs/52585947932/job/162760735697) |
| Serial bridge | All four SPI modes matched RTL in the studio across 170,040 samples. Mode 2 also matched the routed netlist across 27,040 samples. | [Live peers](weave/v2/adapter_test.py) · [Routed replay](weave/v2/gates.py) |
| Formal verification | Lean checks processor traces, the flash launch rule and CRC folding. SAT checks station, receiver and ring properties. | [Proof scope](docs/weave2.md#debug-and-reproduce) · [Verification run](https://github.com/Unlighter/ASIC-/actions/runs/52624665919) |

The timing results come from static analysis. Board and silicon measurements are still outstanding. The USB and Ethernet examples use aligned digital inputs and require suitable external interfaces.

<details>
<summary><strong>Inspect the routed layers</strong></summary>

[Open the routed tile in Tiny Tapeout’s 3D viewer](https://gds-viewer.tinytapeout.com/?model=https://raw.githubusercontent.com/Unlighter/ASIC-/930d10a3b00e227b273222c3a7b5cf381e70b85b/evidence/Weave2.oas&pdk=ihp-sg13cmos5l). Drag to rotate, scroll to zoom and expand **Layers** to inspect individual metal and via layers. The viewer reads [the original OASIS layout](evidence/Weave2.oas) with the IHP SG13CMOS5L layer definitions.

[![A Weave 2 SRAM power connection extracted from the archived GDS](docs/weave2-sram.jpg)](docs/weave2.md#physical-evidence)

[Rebuild the 3D viewer and tour](docs/weave2.md#physical-evidence) from the GDS. Both the browser map and GLB preserve the in-plane coordinates of 4,440,009 metal and via rectangles to the nearest nanometre. Vertical spacing is exaggerated.

</details>

## Reproduce Weave 2

Start in the repository root. Install Python 3.11, Make, Icarus Verilog and Verilator. The default test target runs the four-station pin tests with portable SRAM. The second target uses IHP’s SRAM models.

~~~sh
python3 -m pip install -r test/requirements.txt
make test
make ihp
~~~

For the physical flow, run **Actions → gds → Run workflow** on `main`. The [pin guide](docs/info.md), [instruction set](docs/weave.md#pins-and-instructions), [assembler](weave/asm.py) and [examples](weave/examples) all describe this chip.

The archive check verifies the root design and test inputs, then compares the 3D viewer file byte for byte with the OASIS layout in the Tiny Tapeout archive. It works offline once gdstk is installed. The [verification guide](docs/verification.md#reproduce-the-tests) lists the additional tools for simulation and proofs.

```sh
python3 -m pip install gdstk==1.0.3
python3 weave/v2/release.py
```

To regenerate the interactive map, run `python3 tools/map/build.py` from the repository root. It reads the five Mermaid diagrams above, checks the reported results against the archive and bundles the [studio](lab/Weave.html) with the [bridge project](examples/weave2-bridge.json).

[Development history](docs/history.md) · [Jane Street protocol emulator ASIC competition](https://blog.janestreet.com/protocol-emulator-asic-competition/) · [Development and AI use](docs/verification.md#development-and-attribution) · [Apache 2.0](LICENSE)
