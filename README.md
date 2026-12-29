# Rivet

Rivet is a reprogrammable protocol emulator for Tiny Tapeout. On **Weave 2**, four processors can receive a UART command, exchange a byte over SPI and forward the reply over both UART and I²C. Change the programs over SPI or boot them from external flash.

**[Download the interactive map and studio (ZIP)](https://raw.githubusercontent.com/Unlighter/ASIC-/main/lab/Rivet-Map.zip)** · [Full-size SVG](docs/weave2-map.svg) · [Programming guide](docs/weave2.md) · [Build results](#what-passed)

[![Weave 2 project map. Open the studio, load the serial bridge and follow a byte through four processors. The 50 MHz layout passed three timing corners, ten prechecks and thirteen gate tests.](docs/weave2-map.svg)](docs/weave2-map.svg)

## Run the bridge

1. Extract [Rivet-Map.zip](lab/Rivet-Map.zip) and open **Rivet-Map.html** in Chromium. It works offline.
2. Choose **Run the bridge**. The studio runs the four programs with recorded target inputs and opens station D.
3. Look for **R5 = 02** and **R6 = 01**. Two I²C writes succeeded. The target rejected the middle address, and D recovered without a reset.

Return to **Map** and select any station to inspect it. Use **Focus** to zoom in and **Fit** to see the whole route. Select **Precheck** or **Gate tests** for the individual results.

| Try another experiment | What to look for |
|---|---|
| [Flip an Ethernet bit](docs/weave2.md#ethernet-at-two-bits-per-clock) | Run **Ethernet · clean FCS**, then **Ethernet · injected error**. The first frame triggers a reply. A one-bit error suppresses it. |
| [Recover from a timeout](docs/weave.md#faults-and-replacement) | In **Recover from a timeout**, change station D’s delay from 55 to 12. Run again and compare A’s fault counter. |
| [Compile a different protocol](docs/weave2.md#compile-a-packet-pipeline) | Load a packet filter and change the input bytes. The 31 examples share one UART transport. |

## What passed

These results belong to the **Weave 2** layout on an 8 × 4 IHP SG13CMOS5L tile. The [Tiny Tapeout build](https://github.com/Unlighter/ASIC-/actions/runs/52519401025) used the standard `ttihp27a` flow.

| Check | Result | Evidence |
|---|---|---|
| Layout | Zero routing, KLayout DRC, LVS and antenna errors | [GDS and reports](weave/v2/Weave2-CMOS5L.zip) |
| Timing at 50 MHz | Worst setup +2.941 ns and hold +0.226 ns across three corners | [Timing table](docs/weave2.md#physical-evidence) |
| Tiny Tapeout | 10/10 prechecks and 13/13 functional gate tests | [Precheck](https://github.com/Unlighter/ASIC-/actions/runs/52519401025/job/162533449522) · [Gate simulation](https://github.com/Unlighter/ASIC-/actions/runs/52519401025/job/162533449481) |
| Serial bridge | All four SPI modes matched RTL in the studio across 170,040 samples. Mode 2 also matched the routed netlist across 27,040 samples. | [Live peers](weave/v2/adapter_test.py) · [Routed replay](weave/v2/gates.py) |
| Formal verification | Lean checks processor traces, the flash launch rule and CRC folding. SAT checks station, receiver and ring properties. | [Proof scope](docs/weave2.md#debug-and-reproduce) · [Verification run](https://github.com/Unlighter/ASIC-/actions/runs/52541124390) |

The timing results come from static analysis. Board and silicon measurements are still outstanding. The USB and Ethernet examples use aligned digital inputs and require suitable external interfaces.

<details>
<summary><strong>Inspect the routed layers</strong></summary>

[![A Weave 2 SRAM power connection extracted from the archived GDS](docs/weave2-sram.jpg)](docs/weave2.md#physical-evidence)

[Rebuild the 3D viewer and tour](docs/weave2.md#physical-evidence) from the GDS. Both the browser map and GLB preserve the in-plane coordinates of 4,440,009 metal and via rectangles to the nearest nanometre. Vertical spacing is exaggerated.

</details>

## Choose a build

**The root [info.yaml](info.yaml) selects Relay.** To reproduce the design shown above, use the [Weave 2 SRAM tile workflow](.github/workflows/weave-v2.yml). The builds have separate firmware, pin assignments and verification records.

| Design | Use it for |
|---|---|
| [Weave 2](docs/weave2.md) | Four 256-word programs, dual-slot flash startup and a programmable two-bit receiver |
| [Weave](docs/weave.md) | The original four-station design, its [instruction set](docs/weave.md#pins-and-instructions) and live program replacement |
| [Relay](docs/experiments.md) | Exact waveform matching, autonomous low-speed USB HID enumeration and 10 Mbit/s Manchester Ethernet |
| [Reach](docs/reach.md) | Longer programs with a single 1,024-word store |

[Relay experiments and build commands](docs/experiments.md) · [Protocol catalogue](docs/protocols.md) · [Board guide](docs/bench.md) · [Compare layouts](docs/physical.md#which-build)

## Reproduce Weave 2

The archived release check works offline once gdstk is installed. The [verification guide](docs/weave2.md#debug-and-reproduce) lists the additional tools for simulation and proofs.

```sh
python3 -m pip install gdstk==1.0.3
python3 weave/v2/release.py
```

To regenerate the interactive map, run `python3 tools/map/build.py` from the repository root. It checks the SVG against the archived results and bundles the [studio](lab/Weave.html) with the [bridge project](examples/weave2-bridge.json).

[Jane Street protocol emulator ASIC competition](https://blog.janestreet.com/protocol-emulator-asic-competition/) · [Development and AI use](docs/verification.md#development-and-attribution) · [Apache 2.0](LICENSE)
