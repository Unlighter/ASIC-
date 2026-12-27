# Experiments on the 40 MHz release

[Ethernet inspector](../lab/Frame.html) · [Byte recognizer](../tools/recognize.py) · [Flash loader](../boot/loader.v) · [Layout generator](../tools/layout.py)

## What a flipped bit changes

Save [Frame.html](https://raw.githubusercontent.com/Unlighter/ASIC-/main/lab/Frame.html) locally and open it in a browser. It works offline.

1. Start on **Good frame**. The field at bytes 14–15 reads A51F. The mask FFF0 ignores the four low bits. The receiver sees the expected CRC residue DEBB20E3. The request ends at T2304 and the first transmit sample appears at T2689.
2. Choose **Bad FCS**. The last bit of the last check byte is inverted. The same field passes the mask. TX remains idle.
3. Click **Recompute FCS**. The reply returns. Select byte 14 and flip bit 0. First the integrity check fails. Recompute the FCS again. The frame is now intact, but A41F fails the field test.
4. Set the mask to 0000. The response returns for this EtherType. **Wrong type** demonstrates the independent EtherType check. **Line fault** flips a single Manchester sample and **Short frame** releases carrier one bit early.
5. Choose a 96-clock window and drag the time slider. Export the five digital traces as VCD at 25 ns per clock. The CRC register resets when carrier falls, so the residue in the summary comes from the last carrier-high sample.

The simulator evaluates 1,206 combinational gates and updates 148 flip-flops in parallel every clock. [The generator](../tools/frame.py) uses Yosys 0.52 on the actual `rivet_ethernet` module. The test harness provides synchronized inputs, a fixed 60-byte reply body and one isolated request. The UI decodes the transmitted Manchester samples and checks their FCS. The rest of the chip, PHY, propagation delays and transceiver electronics are outside this simulation.

The [trace comparison](../test/frame_check.py) checks eleven channels, including the internal CRC, receive count and interframe gap, on all 65,374 clocks of thirteen independent Icarus runs. A single disturbed sample at T106 is tolerated. A disturbance at T1500 trips the receiver.

## Handle overlapping requests

A sensor monitor listens for three byte sequences on UART A. Each match emits a command over SPI B. When more than one rule ends at a byte, the longest wins. A matching suffix can start another request immediately.

| Received bytes | SPI reply | Why |
|---|---|---|
| FF A5 09 | None | Noise followed by an incomplete request |
| 5A A5 | 22 | The two-byte rule |
| 5A A5 | 11 | The previous A5 starts the longer A5 5A A5 rule |
| A5 A5 | 33 33 | Both bytes complete overlapping A5 A5 matches |
| 33 A5 5A | None | No final A5 |

Edit [wake.json](../examples/recognize/wake.json). Keys are hexadecimal byte sequences. Values are decimal command bytes. The compiler turns the longest useful suffix into a program counter. A new byte advances the match or selects the longest remaining prefix. There is no explicit history RAM in the chip.

```sh
mkdir -p build
python3 tools/recognize.py examples/recognize/wake.json --prove -o build/wake.relay
python3 tools/recognize_test.py
PYTHONPATH=tools python3 test/recognize_pins.py
PYTHONPATH=tools python3 test/recognize_pins.py --gates
```

The compiler rejects duplicate patterns, empty patterns and code exceeding 64 words. The three example images occupy 33, 36 and 39 words. A gap in time does not end a prefix. The recognizer sees completed bytes, so a missing byte can bring two adjacent segments together.

The proof uses the assembled ROM and the actual Relay RTL. A separate shift register in the checker compares literal suffixes of the accepted byte history. Each stored byte has a validity bit, which distinguishes an initial zero from a received NUL. Yosys checks reset and preservation of the relation at every program location, the destination and value of transfers, and decreasing work after a receive. A blocked send can wait indefinitely. The proof assumes the program word at the current PC comes from the selected ROM. It excludes the electrical inputs and delivery into the lane FIFO. Seven intentionally broken programs must produce counterexamples.

[Gate replay](https://github.com/Unlighter/ASIC-/actions/runs/52143481528) drives the UART at 347 clocks per bit and observes SPI without the host polling it. The archived routed netlist and RTL agree on drive enables and driven levels for all 78,592 checked clocks after startup. This is a functional replay. See [physical results](physical.md) for the separate delayed tests.

## Text interface

Run these from the project root with Python 3.11 or later, Icarus and Yosys 0.52 available on PATH.

```sh
python3 tools/wirelab.py ethernet '{"flip":511}'
python3 tools/wirelab.py ethernet '{"damage":106,"cursor":106}'
python3 tools/wirelab.py recognize '{"a5 5a a5":17,"5a a5":34,"a5 a5":51}'
python3 tools/frame.py
PYTHONPATH=tools python3 test/frame_check.py
```

For an MCP client, install `mcp==1.29.0`. Use the Python executable in that environment with the absolute path to `tools/wirelab.py` and `mcp` as its two arguments. Test stdio with `python3 test/wire_mcp.py`. The server exposes two tools.

* `ethernet` runs the Verilog block, returning the decision, observed field, residue, decoded reply and a window of up to 17 clocks. Bit indices start at zero at the first destination-address bit, least significant bit first. Sample indices include the preamble.
* `recognize` takes a pattern map and returns assembled bytes and the proof result. It limits the number and length of patterns. Each call uses a temporary directory. Neither tool accepts shell commands, source paths or arbitrary HDL.

## Boot from a serial flash

The [loader](../boot/loader.v) is companion FPGA logic. It connects to the existing host pins. Hold the loader and chip in reset together. Release them when the flash is ready for a normal 03 read. Provide a 40 MHz clock, connect flash MISO to `flash_out`, MOSI to `flash_in` and feed the chip's UI2, UI1, UI0 from `chip_select_n`, `chip_clk`, `chip_in`. Keep other host drivers disconnected until ownership changes safely. Both serial interfaces use mode 0. The loader generates 10 MHz for flash and 4 MHz for the chip.

```sh
mkdir -p build
PYTHONPATH=tools python3 boot/slots.py relay -o build/relay-flash.bin
PYTHONPATH=tools:weave python3 boot/check.py
make -f weave/Makefile check
PYTHONPATH=tools python3 boot/slots.py weave --primary build/weave/bridge.bin -o build/weave-flash.bin
```

The 64 KiB file contains two 32 KiB slots. Supply another raw SPI stream with `--backup` to choose a different recovery program. By default both slots carry the same known image. Each slot starts with ASCII RV, target 1 for Relay or 2 for Weave, version 1 and a big-endian 32-bit count of 1–4,096 frames. Each frame has four bytes including the host CRC-8. A big-endian CRC-32/MPEG-2 covers the header and frames. The remaining slot bytes are FF.

The loader buffers the entire stream. Wrong magic, target, length, frame check or slot check moves it to the backup. A second failure leaves chip select inactive and raises `fault`. A complete transfer raises `done`. This is a one-way uploader. It checks flash integrity and assumes a reliable host link. It cannot detect a chip-side rejection or authenticate a publisher. Pin constraints, board electrical design and power-up delay depend on the chosen hardware.

[Eleven simulations and FPGA placement](https://github.com/Unlighter/ASIC-/actions/runs/52145042296) cover both top levels, including the full 4,096-frame boundary. Relay responds to the test UART sequence after boot. Weave sets a marker and drives a pin. The standalone loader uses eight ECP5 memory blocks and met the 40 MHz target with a 128.78 MHz estimate. No board measurements are implied.

## Inspect all seven routing layers

The small [Die viewer](../lab/Die.html) opens immediately on three locations. To select any location on a full die map, build the larger offline viewer and a glTF model.

```sh
python3 -m pip install gdstk==1.0.3 numpy
python3 tools/layout.py
```

Open `build/layout/Rivet-Layout.html` in a current browser. Click the map, drag the section to rotate it and turn individual layers on or off. Save the current section as a PNG. The map widens thin lines for visibility. The section uses the original horizontal coordinates rounded to nanometres. The source GDS digest appears below the viewer.

`build/layout/Rivet.glb` contains all 3,380,970 rectangle fragments after splitting orthogonal polygons and removing identical rectangles. Use a glTF 2.0 viewer with EXT_mesh_gpu_instancing support. One display unit spans 1,000 µm horizontally. The vertical scale is illustrative. Metal1–4 and Via1–3 are included. Device layers and net identities are excluded. The model is for inspection only.

For a silent 24-second tour, install Playwright and put Chromium and FFmpeg on PATH. Run `python3 tools/layout_tour.py`. The camera and layer spacing change while the underlying section geometry stays fixed.
