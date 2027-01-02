# Route Signum on an ECP5

The [wrapper](bridge.v) connects the eight bidirectional pins to FPGA pads. This experiment uses a 50 MHz target and a portable memory model. The [65 MHz timing report](../docs/signum65.md) covers the separate Tiny Tapeout ASIC.

Run `make fpga` from the repository root with Yosys and nextpnr-ecp5. The [workflow](../.github/workflows/fpga.yml) pins the tool versions. Inspect `build/signum-route.json` for utilization and timing and `build/signum-route.log` for placement details.

To inspect the result without running the tools locally, open the [latest successful FPGA run](https://github.com/Unlighter/Signum/actions/workflows/fpga.yml?query=branch%3Amain+is%3Asuccess) and download the `signum-ecp5` artifact. It contains the synthesis log and both route reports.

This is a placement and routing experiment. A board build also needs pin assignments and voltage checks for that board.
