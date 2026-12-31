# Signum development history

[Signum](../README.md) is the current project name. The archived layouts and the v2.0.0 release were built under the name Rivet Weave 2. The physical top cell remains `tt_um_unlighter_weave2` so the GDS, netlist, testbench and reports refer to the same design.

The source tree keeps the `weave/` tool paths, module identifiers and flash format for compatibility. Original receipts retain the repository URL recorded by Tiny Tapeout at build time. The Git tags below preserve earlier work. Select a tag only to reproduce its historical experiments. Each snapshot includes its own build instructions, pinout and test results.

| Snapshot | What it preserves |
|---|---|
| [clock-margin](https://github.com/Unlighter/Signum/tree/history/clock-margin) | Early CMOS5L layout and timing checks |
| [witness](https://github.com/Unlighter/Signum/tree/history/witness) | Run-length recording and exact waveform matching |
| [link](https://github.com/Unlighter/Signum/tree/history/link) | Digital USB and Ethernet experiments |
| [relay](https://github.com/Unlighter/Signum/tree/history/relay) | Two timed lanes, waveform matching and a packet processor |
| [reach](https://github.com/Unlighter/Signum/tree/history/reach) | A larger single program store |
| [weave](https://github.com/Unlighter/Signum/tree/history/weave) | The first four-station SRAM layout |
| [forge](https://github.com/Unlighter/Signum/tree/history/forge) | Weave 2 before the repository root was switched from Relay |

## What changed

The early designs used specialized engines to recognize and reply to a request. Relay added a programmable byte processor. Reach explored program capacity. Weave divided the instruction memory into four private SRAMs so independent programs could keep time on different wires. Weave 2 adds flash startup with fallback and a configurable receiver for two bits per clock.

The earlier chips had different hardware. In particular, Witness recording, complete low-speed HID enumeration and a Manchester Ethernet interface belong to earlier layouts. The current examples demonstrate a programmable UART, SPI and I²C bridge, USB IN responses and a synchronous Ethernet data path with external interface requirements.

The original [Weave 2 layout run](https://github.com/Unlighter/Signum/actions/runs/52519401025) used a separate staging step. The current [Tiny Tapeout workflow](../.github/workflows/gds.yaml) reads the physical design directly from the root. No branch switch or copy step is needed.

The flash utility retains the old slot identifiers for compatibility. Use `weave` for Signum images. The `relay` format belongs to the archived two-lane design.
