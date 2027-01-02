# Inspect the signals and the layout

Run these commands from the repository root. The [laptop guide](../docs/laptop.md) lists the required viewers and the keyboard shortcuts.

| Task | Command |
|---|---|
| Prepare all recorded VCDs in `build/scope` | `python3 tools/scope.py` |
| Open the SPI exchange in Surfer | `python3 tools/scope.py spi` |
| Find the reply on the UART wire | `python3 tools/scope.py uart` |
| Check the four simultaneous UART outputs against RTL | `python3 tools/scope.py --check` |
| Export the two die views, cell rows and XOR gate with KLayout | `python3 tools/layout_views.py` |
| Generate the 3D view of build #28 | `python3 tools/layout.py --plain65` |
| Compare the frozen placement maps with the 65 and 50 MHz layouts | `python3 tools/placement.py --check` |
| Check the saved map and the five SVG diagrams | `make map` |

Use the [site build instructions](../site/README.md) to reproduce the interactive viewer. The [archive checker](frozen.py) explains how the original release stays reproducible after file and module renames.
