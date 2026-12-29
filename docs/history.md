# Rivet development history

[Rivet Weave 2](../README.md) is the competition entry. The Git tags below preserve earlier work. Select a tag only to reproduce its historical experiments. Each snapshot includes its own build instructions, pinout and test results.

| Snapshot | What it preserves |
|---|---|
| [clock-margin](https://github.com/Unlighter/ASIC-/tree/history/clock-margin) | Early CMOS5L layout and timing checks |
| [witness](https://github.com/Unlighter/ASIC-/tree/history/witness) | Run-length recording and exact waveform matching |
| [link](https://github.com/Unlighter/ASIC-/tree/history/link) | Digital USB and Ethernet experiments |
| [relay](https://github.com/Unlighter/ASIC-/tree/history/relay) | Two timed lanes, waveform matching and a packet processor |
| [reach](https://github.com/Unlighter/ASIC-/tree/history/reach) | A larger single program store |
| [weave](https://github.com/Unlighter/ASIC-/tree/history/weave) | The first four-station SRAM layout |
| [forge](https://github.com/Unlighter/ASIC-/tree/history/forge) | Weave 2 before the repository root was switched from Relay |

## What changed

The early designs used specialized engines to recognize and reply to a request. Relay added a programmable byte processor. Reach explored program capacity. Weave divided the instruction memory into four private SRAMs so independent programs could keep time on different wires. Weave 2 adds flash startup with fallback and a configurable receiver for two bits per clock.

The earlier chips had different hardware. In particular, Witness recording, complete low-speed HID enumeration and a Manchester Ethernet interface belong to earlier layouts. The current examples demonstrate a programmable UART, SPI and I²C bridge, USB IN responses and a synchronous Ethernet data path with external interface requirements.

The original [Weave 2 layout run](https://github.com/Unlighter/ASIC-/actions/runs/52519401025) used a separate staging step. The current [Tiny Tapeout workflow](../.github/workflows/gds.yaml) reads the physical design directly from the root. No branch switch or copy step is needed.

The flash utility retains the old slot identifiers for compatibility. Use `weave` for Weave 2 images. The `relay` format belongs to the archived two-lane design.
