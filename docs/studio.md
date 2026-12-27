# Offline development bench

Download [Rivet.html](../lab/Rivet.html), open the saved file and
choose **Lane IDE**. The assembler, simulator, example library and
waveform viewer are embedded. There are no network requests to a
compiler or debugger. Use **Save project** before replacing an example.
Browser storage preserves the latest draft where permitted. A project
file keeps both sources, input schedules, TX presets, wiring, frequency,
run length and breakpoints. It reloads at the start of execution.

## Follow a byte

1. Choose **UART demo**. A sends A6 hex on UIO0. A two-clock patch
   delivers that signal to B on UIO4. After 3,600 clocks at 40 MHz,
   B's RX queue should show A6.
2. Select B, click **Pop RX**, then **Build & reset**. Toggle the
   receiver's IN instruction in the disassembly. Press **Run**. The
   breakpoint stops before the first sample. **Step** advances one
   clock on both lanes, including a clock spent holding an output.
3. Toggle the breakpoint off and run again. Use the slider, zoom or
   click in the plot. Its first row for each lane shows the synchronized
   input at local pin 0. The next four rows show that lane's outputs.
   A midline means the output driver is off. The readout gives the
   sampled pins and post-edge drive/enable in hex. Its PC is the one
   presented before that edge. The register panel stays live.
4. Save VCD for the full trace, including X, Y and the saved register.
   Select the lane to export its source, 65-byte image or 35 SPI frames.
   The frames stage a bank, seal it and poll once. Check each response
   and wait for the new image epoch before sending application data.

Clock zero is the first instruction after bank exchange. Each input
entry such as `0=f 20=0 80=3` sets all four synchronized pins until the
next entry. The independent patch uses these values directly. Pad
readback uses a two-clock pipeline for both the driven signal and
ambient input. TX presets may contain up to four space-separated
hex bytes. Manual queue operations each advance both lanes one clock.
The trace limit is 262,144 clocks. Rebuild after any source or input edit.

## One rule, two buses

Choose **Counter demo**. Two independent masters present 85, 00, 00
hex to A over SPI and to B over UART. Their clock schedules differ.
The first command writes 5. The next two increment and return 6 and
7. The two saved registers finish at 07, even though the lanes never
share that register. Select each lane to inspect the compiled program.
The lanes run without runtime host queue traffic.

```sh
python3 tools/endpoint.py examples/counter.json spi > responder.rv
python3 tools/rivet.py responder.rv -o responder.bin
python3 tools/endpoint.py examples/counter.json uart > serial.rv
```

The [specification](../examples/counter.json) selects a request bit.
Each branch starts with the incoming byte or saved byte. Optional
operations apply a mask, add modulo 256, then XOR. Set `store` to
commit the result. The reply is the computed byte. Change `add` to
3 in the zero branch. Now 85, 00, 00 should reply 05, 08, 0B. Both
transport templates share the generated decision and merge identical
instruction suffixes. Assembly rejects a program that exceeds 32 words.

Use mode 0 SPI, MSB first, with 24–200 system clocks per half-phase.
Keep CS low across the command and a dummy byte. Only the second byte
has a response on MISO. Allow at least 12 clocks with CS high before
the next request. The UART template expects 115200 baud, 8N1 at a
40 MHz system clock. Wait for the complete response before sending
another command. The counter updates when the command is accepted.
Truncating the response does not roll back state. A reset or image
exchange clears it.

The browser models digital lane logic at the synchronized pin boundary.
It omits electrical timing, asynchronous host SPI sampling and the
[USB and Ethernet engines](links.md). Use the cocotb tests for these.
The [browser differential test](../test/machine.js) compares every
firmware byte and every reference clock. The optional
[Chromium test](../test/studio.py) needs Playwright and a local Chrome
or Chromium installation. Run it after `make vectors protocols` and
`python3 tools/bundle.py`.

[Watch the 48-second walkthrough](Rivet-demo.mp4). To rebuild the silent
1080p tour from the current standalone app, install Playwright, Chrome
or Chromium, and FFmpeg with libx264. Run `python3 tools/bundle.py`
followed by `python3 tools/tour.py`. The script checks the displayed
results before capturing eight six-second views of the simulator.

## Relay and waveform editing

[Relay](relay.md) adds a third assembler, live register view, step and
run controls, a UART-to-SPI system model, input schedules, source and
image downloads, SPI upload and waveform export. Start with **bridge**
and then try **hysteresis**. The other examples open with queued byte
peers and a synchronized input recording. Edits run locally.

In **hysteresis**, change `191 < x` to `220 < x`, build and run again.
Open **Instructions & breakpoints**. Choose a row to stop just before
its next fetch. Each row shows the hexadecimal PC, binary word in hex
and decoded instruction. The current source line appears above the
registers. **Run** resumes to the next stop or the clock budget.
**+1 clock** advances even at a breakpoint. Source changes clear stops.
**Save .rpy** keeps the structured source and **Save assembly** exports
the generated register map and instruction listing. See the
[language guide](relay.md#write-a-higher-level-program).

In **Witness**, select **USB FS** or **RMII**. Change the reply byte and
choose **Rebuild reply**. The compiler recalculates line encoding and
checksum, then measures the combined store occupancy. Some RMII payloads
exceed 64 rows. Change the reply or shorten its run count. **Flip a bit**
tests the observed request separately from the stored reply. See
[the timing and framing limits](links.md#two-clock-aligned-exchanges).

## Inspect pin traces

**Pin traces** holds 14 simulated windows from all nine release tests.
Choose **Ethernet · frame turnaround** to measure carrier fall to TX
enable, or **I²C · reply timing** to measure an eight-clock marker.
Select A or B with its slider. Click the plot to place it, choose a
signal for edge navigation and use the previous and next buttons.
Zoom centers on the active cursor. The delta and logic values always
refer to the original samples. **Save VCD** downloads the entire window.

Run `make captures` to reproduce the data. A temporary monitor reads
only the top-level input pins at the rising edge, then reads the
registered output pins 1 ns later to allow zero-delay RTL to settle.
Both sets of values share a sample index. The window extractor checks
packet lengths, the equality of the two USB retransmissions, the I²C
gate and reply durations, and the bounds on the Ethernet turnaround.
It encodes each channel as an initial value and every transition.
The VCD labels time relative to the start of the selected window.
No delays from the physical replay are folded into the display.
