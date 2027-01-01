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

### Recreate the measurements

For the **65 MHz RTL** example install [Icarus Verilog](https://steveicarus.github.io/iverilog/). Make sure both `iverilog` and `vvp` are on your PATH. Run the following to compile the current source, load the four programs over simulated SPI and check all 802 samples.

```sh
python3 tools/scope.py --check
```

The check compares the actual pin values with the expected two frames and compares the PC and pin trace with the saved VCD. Zero on this time axis is the first sample after group launch. For your own experiments, `--capture` overwrites the local copy of `docs/traces/uart65.vcd`.

The other six windows come from the **archived 50 MHz reference netlist**. USB runs at its own 48 or 24 MHz clock. To regenerate them on Linux or WSL, install Icarus, curl and sigrok-cli, then follow the [gate replay instructions](../site/README.md#regenerate-the-waveform-plots). The [processor proof](verification.md#proof-boundaries), functional simulations and static timing checks answer different questions. None measures a fabricated chip.
