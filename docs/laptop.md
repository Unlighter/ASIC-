# Inspect Signum on your laptop

You can open the captured signals without compiling the chip. Surfer reads the changes on a wire over time. KLayout shows the shapes that implement the circuit. Both can run locally.

Start in a terminal in the folder where you want the source.

```sh
git clone https://github.com/Unlighter/Signum.git
cd Signum
```

All commands below start in that folder. Use Python 3.11 or later. On Windows, use `py -3` in place of `python3`. If you already have a clone, update it before running these commands.

## Open a waveform in Surfer

Install [Surfer](https://surfer-project.org/) for your operating system. The commands below use the command interface in Surfer 0.7.0. Open the first example with

```sh
python3 tools/scope.py uart65
```

If the terminal cannot find Surfer, supply the path to its executable. For example, on Windows use `py -3 tools/scope.py uart65 --surfer "C:\Tools\surfer.exe"`. On macOS you can point to the binary inside the app bundle.

The four upper rows should change together. Each UART sends two copies of `0x55`, low bit first. The fifth row shows when station A enables its driver. Read the data only while that row is high. The last row shows station A’s program counter in hexadecimal. Addresses 03 and 05 stay on the bus while the preceding delay instructions count down in the [program](../examples/signum-uart65.json). The time axis uses picoseconds. Adjacent edges are 615,360 ps apart at the simulated 15,384 ps clock period.

![Four UART transmitters, output enable and station A program counter in Surfer](scope/uart65.png)

Run one command at a time. Close the window to return to the prompt.

| Command | Capture | What to check |
|---|---|---|
| `python3 tools/scope.py spi` | bridge | SELECT goes high. Read MOSI and MISO on the eight falling SCK edges. |
| `python3 tools/scope.py uart` | bridge | Find the low start bit, then read the eight bits of the reply, least significant first. |
| `python3 tools/scope.py i2c` | bridge | Locate the longer low SCL interval and the two acknowledgements. |
| `python3 tools/scope.py usb-full` | usb_full | Compare DP and DM while DRIVE is high. The packet carries DATA0 and byte FF. |
| `python3 tools/scope.py usb-low` | usb_low | Look for a NAK and both lines low during end of packet. |
| `python3 tools/scope.py ethernet` | ethernet | Compare the valid frame with a separate run containing one flipped bit. BAD_TX_EN stays low. |

The launcher extracts the VCD files and writes a command file for each view in `build/scope/`. A VCD records value changes. A SUCL file tells Surfer which signals and time range to display. Use `python3 tools/scope.py` without arguments to prepare all files without opening the viewer. You can also drag a VCD into Surfer, expand its scope and double-click the signals you want. To save your own picture, use your operating system’s window capture shortcut.

### Match the two time scales

Open the [SPI plot](traces/spi.svg) and compare it with the SPI preset in Surfer. Both show the same four wires. The plot adds the bit numbers above the signals. In the [UART plot](traces/uart.svg), look for the start of the reply at cycle 10,075. At 50 MHz each cycle takes 20,000 ps, so the falling edge appears at 201,500,000 ps in Surfer. The SPI, UART and I²C presets all select different wires from `bridge.vcd`.

Use `make figures` from the repository root to check the plotted edges against the VCD files. This check needs only Make and Python. It also compares the colors and labels in the [UART timing sweep](uart-margin.svg) with the recorded decisions.

### Recreate the measurements

For the **65 MHz RTL** example install [Icarus Verilog](https://steveicarus.github.io/iverilog/). Make sure both `iverilog` and `vvp` are on your PATH. Run the following to compile the current source, load the four programs over simulated SPI and check all 802 samples.

```sh
python3 tools/scope.py --check
```

The check compares the actual pin values with the expected two frames and compares the PC and pin trace with the saved VCD. Zero on this time axis is the first sample after group launch. For your own experiments, `--capture` overwrites the local copy of `docs/traces/uart65.vcd`.

The other six windows come from the **archived 50 MHz reference netlist**. USB runs at its own 48 or 24 MHz clock. To regenerate them on Linux or WSL, install Icarus, curl and sigrok-cli, then follow the [gate replay instructions](../site/README.md#regenerate-the-waveform-plots). The [processor proof](verification.md#proof-boundaries), functional simulations and static timing checks answer different questions. None measures a fabricated chip.

## Plot the frozen layouts

The colored placement maps answer a different question from the metal views. They show **which cells occupy each part of the die**. Open the [65 MHz map](placement-65.png) for the current chip or the [50 MHz map](placement-50.png) for the release used in the protocol trial.

To regenerate both maps on Linux, install the DejaVu Sans fonts and run the following from the repository root.

```sh
python3 -m pip install gdstk==1.0.3 Pillow
python3 tools/placement.py
```

The script verifies the SHA-256 digest of each GDS, then reads the placement boundary on layer 189, datatype 4. It applies each instance’s rotation and reflection and matches each SRAM to the station coordinates in that build’s configuration. Inside the macros it shows Metal 4. The gaps between cells help distinguish their edges at screen resolution. Use KLayout for detailed dimensions.

The resulting files are `build/placement/placement-65.png` and `build/placement/placement-50.png`.

| Top-level cell group | 65 MHz | 50 MHz |
|---|---:|---:|
| SRAM | 4 | 4 |
| Registers | 2,035 | 2,035 |
| Logic, including inverters | 11,996 | 11,880 |
| Buffers | 9,762 | 6,045 |
| Delay cells | 4,741 | 5,075 |
| High and low ties | 2,477 | 2,477 |
| Fillers, decoupling and antenna cells | 59,152 | 63,018 |
| **Total** | **90,167** | **90,534** |

These figures count each memory once. They exclude routing vias and cells nested inside a memory. A flip-flop count in a synthesized model can differ from the number of placed registers.

## Open the chip in KLayout

Install [KLayout](https://www.klayout.de/build.html). For interactive viewing you only need the OASIS file and a layer preset. OASIS and GDS are two formats for the shapes of the same routed design. A layer preset changes which shapes you see and how the viewer draws them.

1. Choose **File → Open** and select [Signum.oas](../evidence/signum65/Signum.oas). The top cell is `tt_um_unlighter_signum`.
2. Show the full hierarchy with the `*` key. Press **F** to fit the die in the window. Four large rectangles in two pairs are the station memories.
3. Choose **File → Load Layer Properties**. Open [routing.lyp](klayout/routing.lyp) for the violet wiring view or [mono.lyp](klayout/mono.lyp) for grayscale. In the Layers panel, toggle Metal 4 to see the tracks below the supply stripes. Zoom in with the mouse wheel.
4. Load [cells.lyp](klayout/cells.lyp) to inspect the transistors, contacts and first metal layer. For the rows shown below, zoom to the area around **930.240 µm, 474.475 µm**. The rectangle in the screenshot spans 30 × 17 µm.
5. In the Cells panel, find `sg13cmos5l_xor2_1`, open it as the new top cell and fit the view again. This shows one two-input XOR from the IHP library, without the wires placed over it by the router. Reopen `tt_um_unlighter_signum` to return to the whole die.

The four memory blocks each hold 256 instructions of 32 bits. The violet and blue lines mark different levels of wiring. Vias join two adjacent levels. At this scale many tracks fall within one screen pixel, so use the layout file to inspect a particular connection.

[![Routing and four memories](klayout/routing.png)](klayout/routing.png)

| Placed logic near the selected gate | XOR cell by itself |
|---|---|
| ![Rows of IHP cells in the routed design](klayout/rows.png) | ![IHP two-input XOR](klayout/xor.png) |

In the close-ups, green is active silicon, orange is gate polysilicon, pale yellow marks contacts and blue is Metal 1. The XOR output is high when exactly one input is high. The IHP standard-cell geometry is from the [IHP Open PDK](https://github.com/IHP-GmbH/IHP-Open-PDK), Apache 2.0.

### Export the four pictures

The checked-in PNGs are KLayout exports. You can produce them without opening the desktop app. These commands create an isolated Python environment on Linux or macOS.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install klayout==0.30.5
.venv/bin/python tools/layout_views.py
```

On Windows use PowerShell in the repository folder.

```powershell
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install klayout==0.30.5
.venv\Scripts\python.exe tools\layout_views.py
```

The [exporter](../tools/layout_views.py) prints the input checksum, cell name and coordinates. It writes `mono.png`, `routing.png`, `rows.png`, `xor.png` and the three layer presets under `build/klayout/`. It opens the chip read-only. You can change the palette in a copy of the script without changing the design or its timing.
