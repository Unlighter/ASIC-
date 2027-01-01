# Signum development history

[Signum build #28](signum65.md) uses the current four-SRAM design at 65 MHz. [Build #23](65mhz.md) was a separate 65 MHz route with a fifth, decorative macro. [v2.0.0](architecture.md#archived-50-mhz-release) records the 50 MHz baseline used for the programming experiments.

A GitHub link containing `/tree/` and a commit hash opens the files as they were on that date. Renaming a repository cannot change those files without changing the commit hash. Start from [main](https://github.com/Unlighter/Signum) for the latest documentation or the [exact build source](https://github.com/Unlighter/Signum/tree/46fd5279043b873681b698202bb6ca679c4341af) to reproduce the current chip.

The layout, testbench and reports must agree on the physical cell names. Original tool logs, receipts and tagged source therefore retain the identifiers recorded at build time. The [archive checker](../tools/frozen.py) maps today's paths back to the released files before verifying their hashes.

Use the snapshots below to reproduce earlier experiments. Each snapshot includes its own build instructions, pinout and test results.

| Snapshot | What it preserves |
|---|---|
| [clock-margin](https://github.com/Unlighter/Signum/tree/history/clock-margin) | Early CMOS5L layout and timing checks |
| [witness](https://github.com/Unlighter/Signum/tree/history/witness) | Run-length recording and exact waveform matching |
| [link](https://github.com/Unlighter/Signum/tree/history/link) | Digital USB and Ethernet experiments |
| [relay](https://github.com/Unlighter/Signum/tree/history/relay) | Two timed lanes, waveform matching and a packet processor |
| [reach](https://github.com/Unlighter/Signum/tree/history/reach) | A larger single program store |
| [Four-station prototype](https://github.com/Unlighter/Signum/tree/b27c0a9f701b86776824917390b937d79613c55c) | The first four-station SRAM layout |
| [forge](https://github.com/Unlighter/Signum/tree/history/forge) | Staging build before the four-station design moved to the repository root |

## What changed

The early designs used specialized engines to recognize and reply to a request. Relay added a programmable byte processor. Reach explored program capacity. The four-station prototype divided the instruction memory into four private SRAMs so independent programs could keep time on different wires. Signum adds flash startup with fallback and a configurable receiver for two bits per clock.

The earlier chips had different hardware. In particular, Witness recording, complete low-speed HID enumeration and a Manchester Ethernet interface belong to earlier layouts. The current examples demonstrate a programmable UART, SPI and I²C bridge, USB IN responses and a synchronous Ethernet data path with external interface requirements.

The original [four-station layout run](https://github.com/Unlighter/Signum/actions/runs/52519401025) used a separate staging step. The current [Tiny Tapeout workflow](../.github/workflows/gds.yaml) reads the physical design directly from the root. No branch switch or copy step is needed.

Use the `signum` target in the [flash utility](../boot/slots.py) for four-station images. The `relay` format belongs to the archived two-lane design.
