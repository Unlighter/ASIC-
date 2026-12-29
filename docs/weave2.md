# Rivet Weave 2

**What happens if one bit changes on the wire?** Download [the offline studio](https://raw.githubusercontent.com/Unlighter/ASIC-/main/lab/Weave.html) and open it in a recent Chromium browser. Choose **Ethernet · clean FCS** and press **Run**. On UIO0 and UIO1 the reply starts after the complete input frame. Select **Markers & events**. M0 is high for all 288 reply clocks. Switch to **Ethernet · injected error** and run again. B counts the rejection, D counts the injection and A stays silent.

Both examples execute the same four programs. In the injected version a bit flips at symbol 124 before the CRC calculation. Clear bit 5 of the receiver mode by changing 47 to 15 and rerun. The reply returns. To change the payload, build a different [reply program](../weave/v2/rmii.py) and paste it into station A.

## Which chip is running?

| Design | What it does | Build |
|---|---|---|
| [Relay](physical.md) | Two timed lanes and a byte processor, exact request matching, autonomous USB HID enumeration, Manchester Ethernet | Root Tiny Tapeout project |
| [Weave](weave.md) | Four independent 256-word processors, four 256 × 32 SRAMs, exception handlers and peer replacement | Original 50 MHz SRAM layout |
| Weave 2 | Same processor ISA, direct dual-slot flash boot, programmable two-bit receiver, Ethernet integrity checks and event delivery | [Separate Tiny Tapeout job](../.github/workflows/weave-v2.yml) |

The chips have distinct pinouts. The waveform recorder and complete HID enumeration demo belong to Relay. Weave 2 uses software for USB IN transactions and Ethernet transmission. Ethernet and USB examples use different reference clocks. Each example specifies its own frequency. The root `info.yaml` still selects Relay. To reproduce Weave 2, use the **Weave 2 SRAM tile** workflow and the matching archive below. [Development and AI use](verification.md#development-and-attribution) apply to this version too.

### Physical evidence

The [50 MHz Tiny Tapeout run](https://github.com/Unlighter/ASIC-/actions/runs/52519401025) produced an 8×4 IHP SG13CMOS5L layout with four SRAMs. [Download the archive](../weave/v2/Weave2-CMOS5L.zip) or [inspect the receipt](../weave/v2/receipt.json). The archive includes the exact generated project inputs, routed netlist, SPEF, GDS, OASIS, LEF, timing summaries, power connectivity and precheck and gate test reports.

| Nominal interconnect, 20 ns clock | Worst setup slack | Worst hold slack |
|---|---:|---:|
| Fast, 1.32 V, −40 °C | +10.566 ns | +0.226 ns |
| Typical, 1.20 V, 25 °C | +9.194 ns | +0.467 ns |
| Slow, 1.08 V, 125 °C | +2.941 ns | +0.865 ns |

The fast SRAM library uses −55 °C. The build reports zero final routing, KLayout DRC, LVS, antenna, power-grid, fanout, slew and capacitance violations. KLayout is the DRC engine for this build. The separate GDS check finds physical overlap at all 416 SRAM supply pins and verifies all 36 LEF supply trunks against Metal4 drawing and pin layers. All [ten prechecks](https://github.com/Unlighter/ASIC-/actions/runs/52519401025/job/162533449522) and [13 functional gate tests](https://github.com/Unlighter/ASIC-/actions/runs/52519401025/job/162533449481) passed. The latter include flash startup and fallback, USB at both speeds, Ethernet, the programmable receiver and the four-station capacity and isolation tests.

The [additional replay](../weave/v2/gates.py) clocks the exact archived Verilog netlist with functional cell models. It serially uploads each of the eight built-in studio projects and the mode 2 serial bridge. It checks UO, UIO data and UIO enables against [RTL trace hashes](../weave/v2/captures.json) after each launch. For the bridge, all 27,040 observations of these pins agree with the closed-loop RTL test. These checks exclude propagation delays. The separate timing analysis above uses extracted parasitics.

[An earlier 60 MHz attempt](https://github.com/Unlighter/ASIC-/actions/runs/52316993818) failed setup by 2.87 ns and left routing and DRC errors. At 50 MHz a [previous revision](https://github.com/Unlighter/ASIC-/actions/runs/52499726072) passed precheck with one transition and two load violations. Excluding the weakest buffer fixed those electrical limits. Shorter clock trunks and extra hold margin resolved the remaining hold failure. The table describes the released layout only. Pad timing, board interoperability and fabricated silicon remain unmeasured.

Run from the repository root with Python, gdstk 1.0.3 and NumPy. The first check works offline. The second also fetches pinned IHP models and rebuilds the exact inputs for comparison. The gate replay uses Icarus and sigrok-cli. The tour uses Chromium, Playwright and FFmpeg.

```sh
python3 weave/v2/release.py
python3 weave/v2/release.py --rebuild
python3 weave/v2/gates.py
python3 tools/layout.py --weave2
python3 test/layout_check.py --weave2
python3 tools/layout_tour.py --weave2
```

The last three commands create a standalone HTML viewer, an instanced GLB and a silent video in `build/layout/weave2`. The HTML and GLB contain the Metal1 through Metal4 and Via1 through Via3 drawing layers. The checker reconstructs all 4,440,009 rectangles in both exports and compares its in-plane coordinates with the GDS to the nearest nanometre. Layer thickness and spacing in the vertical direction are illustrative.

## Program the chip

Use [the Weave instructions, register map and link protocol](weave.md#pins-and-instructions) with the following changes. An accepted write now passes through a local register before reaching the SRAM. Ready stays low until the last pending write completes. A delegated start is delayed one cycle so the SRAM can fetch its entry word. A stop cancels that start. The SPI host still waits at least six system clocks between commands.

Each normal SPI command is a 32-bit mode-0 exchange. Send the command byte, a big-endian 16-bit value and a CRC-8 byte using polynomial 07, initial zero. Raise CS after each frame. The first 16 bits read back report the **previous** frame. Successful writes return 5A followed by the opcode. Keep SCK at or below one tenth of the system clock. Use [the host driver](../tools/host.py). Commands below are in hex.

### Start without a host

[Pin assignments and wiring](../weave/v2/pins.md) cover the reset strap. In host-only mode, disconnect flash and hold UI0 low through reset release. For flash startup, hold UI0 high until the strap has been sampled. Keep host CS high. Wait for external flash power-up before releasing reset. UO7 must stay pulled high when the tile is unselected.

```sh
mkdir -p build
export PYTHONPATH=weave:weave/v2:tools:boot
python3 weave/driver.py weave/examples/uart.w weave/examples/filter.w weave/examples/spi.w weave/examples/receipt.w -o build/bridge.spi
python3 weave/v2/pipeline.py programs/ibus.rpy -o build/backup.spi
python3 boot/slots.py weave --primary build/bridge.spi --backup build/backup.spi -o build/boot.bin
```

The controller reads a 24-bit address with SPI command 03 at the system clock divided by eight. Slots start at byte 0 and 32768. Each slot starts with bytes 52 56 02 01 and a big-endian frame count from 2 through 4096. The last frame must be a group launch with a nonzero four-bit mask. Earlier frames may only clear a station, set its entry and trap vector, or supply instruction halves. Every frame has CRC-8. A big-endian CRC-32/MPEG-2 over the header, count and frames closes the slot.

Writes stream into stopped stations. The controller delays launch until the trailer matches. Rejection clears station metadata before retrying. After two failures the SPI host can reload the empty stations. Query 44 to read bit 0 for flash requested, bit 1 for backup attempted and bit 2 for both slots failed. UO7 stays high after any flash attempt. CRCs detect transmission errors. They do not authenticate software.

### Configure the receiver

Keep D’s pins released. With the receiver enabled, hardware masks D's two output enables. UIO6 carries the first bit of each pair, UIO7 the second. UI7 high marks valid pairs. A falling valid interval of at least one sampled clock ends a frame. Both data and valid run through two input registers. Keep them synchronous with the reference clock. Event pulses replace input 2 on A for accept and B for reject. C sees the table output and D sees each applied bit flip. UO4 mirrors the table output. The other three marker pins retain their station assignments.

| Command | Meaning |
|---|---|
| 50 | Mode bits 0 enable, 1 check preamble, 2 check FCS, 3 compare field, 4 run table, 5 inject error. Write zero to abort and disable, including during stuck valid. An accepted mode write clears result counters. |
| 51 | Exact pair count including preamble and FCS. Zero disables length matching. Counts above 16,383 cause overflow. |
| 52, 53 | Zero-based start pair and 16-bit little-endian match over eight consecutive pairs. Missing or truncated fields reject. |
| 54 | Top two bits select XOR mask. Low 14 bits select the pair index. The same fault repeats in each frame. |
| 55 | Bits 15…10 mode, 9…6 terminal state, 5…0 reason mask. From bit 0 upward the reasons are preamble, length, FCS, field, table and overflow. |
| 56 | Busy, enabled and the last completed pair count. |
| 57, 58 | Low and high halves of the last raw CRC register. |
| 59 | Saturating reject and accept counts in high and low bytes. |
| 80…BF | Table row at 4 × current state + pair. Bits 3…0 select the next state, bit 4 emits a pulse, bit 5 records a sticky rejection. |

Disable before writing 51…54 or the table. Rejected settings return E050. A new frame starts in state zero. The table runs on all valid pairs including the preamble. Generate a table for overlapping matches and paste the JSON into the receiver panel.

```sh
python3 weave/v2/patterns.py --emit 313 --reject 320
```

The compiler keeps the longest matching prefix after each transition. It rejects configurations needing more than 16 states. [The seeded challenge](../weave/v2/challenge.py) uses a separate literal suffix search to score every output pulse and frame decision. It tests a frozen compiler against generated inputs. No external blind judging was involved.

### Two rates of USB

```sh
PYTHONPATH=weave python3 weave/v2/usb_in.py 127 15 --data ff > build/data.w
PYTHONPATH=weave python3 weave/v2/usb_in.py 127 15 --low-speed > build/nak.w
```

The first image samples a full-speed IN token at four clocks per bit using 48 MHz. The second samples low speed at sixteen clocks per bit using 24 MHz. UIO0 is D+ and UIO1 is D−. The programs match one compiled token including sync, PID, address, endpoint, CRC5, stuffing and EOP. They check the two wires on successive clocks in each cell. A mismatch enters a timed recovery handler. Replies use stuffed NRZI and either NAK or DATA0 with a compiled CRC16. The compiler checks the 256-word limit after stuffing. The tests assume aligned digital inputs. This does not establish USB compliance, clock recovery, arbitrary packet parsing, handshake retries or enumeration on Weave 2.

### Ethernet at two bits per clock

With the system clock at 50 MHz the interface carries 100 Mbit/s in each direction. The test peer supplies a clean valid interval and aligned pairs like an RMII receiver. It sends seven 55 bytes, D5, a 60-byte Ethernet II body and a four-byte FCS. The receiver checks the first 32 pairs, CRC residue DEBB20E3 and EtherType 88B5. The field begins at pair 80 and its register value is B588. Configure limit 288 and mode 15 decimal.

```sh
PYTHONPATH=weave python3 weave/v2/rmii.py --payload 5249564554 > build/answer.w
```

The compiler turns a reply into a sequence of drive instructions and timed holds. A waits for acceptance, leaves an idle interval, then sends 288 pairs on UIO1:0 with UO1 high. The default reply fits 60 words. It has fixed addresses and payload. Incoming frames during transmission are not queued. The pin test checks the complete frame, a 57-clock gap, FCS residue and silence after the selected fault. Physical use requires an external PHY and appropriate handling of carrier, clock and valid. There is no analog front end, CRS_DV reconciliation or full MAC.

## Connect UART, SPI and I²C in one image

Download the [serial bridge project](../examples/weave2-bridge.json) and open it in the studio. Run once. Station A rejects a three-clock false start and a byte with an invalid stop bit. Watch B send `35 81 0F` to a mode 2 SPI target. C captures the separate return values `C2 55 8E`. On the same chip, C sends those values back over UART while D writes them to an I²C target at address 52 hex. The target stretches the first transfer by 137 clocks and rejects the second address. D finishes the third transfer without a reset. In the inspector, select D and check R5 for two successful writes and R6 for one NACK.

| Station | Signals | Job |
|---|---|---|
| A | UIO0 RX | Detect a start, confirm it at the midpoint, then sample 8N1 and check the stop bit |
| B | UIO2 MOSI, UIO3 SCK, UO2 select | Send each accepted byte MSB first at 2.5 MHz with active-high select |
| C | UIO4 MISO, UIO5 TX | Use B’s marker and the two input registers to align the return samples, then send the result to D and the UART |
| D | UIO6 SDA, UIO7 SCL | Make an open-drain address and data write, wait for SCL release, check both acknowledgements and issue STOP |

All four programs use a 50 MHz reference. Use a common ground, compatible I/O levels, external I²C pull-ups and an inverter if the SPI target requires active-low select. Hold UI0 low through reset, keep the two-bit receiver disabled, then load the image over the separate host SPI interface. Pace the requests. Allow a complete UART response and I²C transaction to finish before the next request. This demo has one-byte mailboxes and assumes a single I²C controller.

```sh
mkdir -p build
PYTHONPATH=weave:tools python3 weave/v2/serial_bridge.py --mode 2 --baud 115200 --khz 400 --address 0x52 -o build/adapter.spi
make -f weave/v2/Makefile adapter
```

[The firmware generator](../weave/v2/serial_bridge.py) schedules UART samples relative to each detected start. [The live peer test](../weave/v2/adapter_test.py) responds to changes on the pins. It checks every SCK edge, measures SCL periods and rejects active-high drive on the open-drain wires. The studio and RTL agree on 170,040 samples across the four runs. The test runs modes 0 and 1 at 100 kHz I²C, modes 2 and 3 at 400 kHz, with UART rates of 57,600, 115,200, 115,200 and 230,400 baud respectively. [A separate decoder](../weave/v2/adapter_decode.py) uses sigrok to recover the simulated SPI, UART and I²C pin data. In the studio, the external inputs replay one recorded peer. Changing firmware there does not reschedule the target responses.

## Compile a packet pipeline

```sh
PYTHONPATH=weave:tools python3 weave/v2/pipeline.py relay/bridge.rr --data 311223 --json -o build/bridge.json
PYTHONPATH=weave:tools python3 weave/v2/pipeline.py programs/dallas_rom.rpy -o build/dallas.spi
```

Open `build/bridge.json` in the studio and run. A receives 31, 12, 23. The third byte is the XOR of the first two. B sends the sum 43 to C, which transmits it on UIO4. D counts C's marker pulses. Change the last byte to break the check. The CLI also accepts an individual record-rule JSON object and a subset of Relay assembly with one input route and one output route. The adapter maps four-bit diagnostic writes to marker pulses. It does not preserve Relay pin timing. At 40 MHz the examples transport bytes at 1 Mbaud, 8N1, with a twelve-bit input interval. Failed deadlines can halt a parser, so check processing time and restart policy when changing the stream.

The [31 regression cases](../weave/v2/routes.json) include structured sources, assembly parsers and generated rules. The peer loads all four images through SPI, sends 1,824 UART bytes, then checks 86 reply bytes from 935,431 clock observations. Sigrok decodes the output UART. This tests the byte filters over a common transport. The count includes variants and synthetic records.

## Debug and reproduce

The [studio](../lab/Weave.html) is a single downloadable HTML file. It compiles four programs, lists words and source lines, simulates all four stations together, breaks on PC, saves projects and exports VCD, SPI or two-slot flash. A straight-line timed block uses `.rate`, `.at` and `.end` to align instructions to absolute symbol deadlines rounded to the nearest clock. Variable control flow inside the block is rejected. This is a local schedule check. Other paths can still jump into the block.

Yosys lowers the complete digital top to 17,783 combinational operations and 2,029 flip-flops for the browser. These counts describe the simulator. Four synchronous memories are modeled separately. WebAssembly uses two-state values with unknowns mapped to zero. Fast preload deposits idle SRAM, metadata and receiver settings directly. Serial upload exercises the SPI input. Flash boot reads the two-slot image through the simulated pins. The eight examples match Icarus for 3,591 output samples, each covering UO, UIO data and UIO enables. Sigrok separately checks the SPI byte and both USB replies.

Use Python 3.11 or later with the [test requirements](../test/requirements.txt), Icarus, Verilator, Yosys 0.52, Lean 4.19.0, Chromium, Playwright and sigrok-cli. The [workflow](../.github/workflows/weave2.yml) specifies the tools used in CI.

```sh
make -f weave/v2/Makefile check pins
make -f weave/v2/Makefile ihp
make -f weave/v2/Makefile proof
make -f weave/v2/Makefile replay
make -f weave/v2/Makefile routes mutations
PYTHONPATH=weave:tools python3 weave/v2/challenge.py --seed 0x01234567 --count 20
```

[The processor proof](weave.md#what-is-proved) applies to the unchanged engine. The new [Lean proof](../weave/v2/Boot.lean) compares all 111 loader state bits and 33 observable output bits with an independent specification. It proves that, from reset, every committed launch carries a nonempty mask and a matching trailer and that the two-bit CRC update agrees with serial folding on any list of pairs. Yosys SAT checks the station invariant and single-edge properties of the receiver and ring with arbitrary SRAM reads. Twenty-four targeted edits must each produce a counterexample. These proofs leave the external flash device, SRAM implementation, physical timing and complete system behavior outside their scope.

[The separate mutation campaign](../weave/v2/mutations.json) records the first externally visible difference for 40 flash and 70 receiver edits. The operator list comes from [the shared generator](../test/mutations.py). Two structural reset-loop edits are excluded. One breaks loop termination in simulation. Two data-path changes survived the initial suite. A high-to-low injected bit and disabling reception while valid remains high now expose them. This measures observable differences from the baseline, including status changes. It does not imply complete error coverage.

The board-neutral [ECP5 route](https://github.com/Unlighter/ASIC-/actions/runs/52459575699/job/162284936109) used 7,148 of 24,288 combinational sites and four DP16KD blocks. An earlier build on the default speed grade missed the 50 MHz constraint at 46.42 MHz. With the revised permission logic and speed grade 8 the routed estimate reached 69.02 MHz. A physical board, pin constraints and a measured clock remain outstanding.

## Local hardening and the six-hour limit

Use the [standard workflow](../.github/workflows/weave-v2.yml) first. It stages this variant in a disposable checkout, runs [Tiny Tapeout’s tagged action](https://github.com/TinyTapeout/tt-gds-action/blob/ttihp27a/action.yml), and requires separate precheck and gate jobs. The generated files replace the root project in that checkout. Do the same locally in a separate worktree so Relay remains intact.

The [local guide](https://tinytapeout.com/guides/local-hardening/) lists the prerequisites, including Docker. Match the tagged action’s `librelane-version` input, which was 3.1.0 at this build. The following commands assume a Git clone, a fresh virtual environment, Python 3.11 and a running Docker daemon.

```sh
git worktree add --detach ../rivet-weave2-local HEAD
cd ../rivet-weave2-local
python3 weave/v2/build.py --tile
cp -R build/weave-tile/. .
git clone --depth 1 https://github.com/TinyTapeout/tt-support-tools tt
python3 -m pip install -r tt/requirements.txt
python3 -m pip install librelane==3.1.0
export PDK=ihp-sg13cmos5l
export PDK_ROOT="$HOME/ttsetup/pdk"
mkdir -p "$PDK_ROOT"
./tt/tt_tool.py --pdk "$PDK" --create-user-config
./tt/tt_tool.py --pdk "$PDK" --harden
./tt/tt_tool.py --pdk "$PDK" --print-warnings
./tt/tt_tool.py --pdk "$PDK" --create-tt-submission
```

If a hosted job exhausts the six-hour budget, the [analog template](https://github.com/TinyTapeout/ttihp-analog-template/blob/main/.github/workflows/gds.yaml) shows the allowed packaging path. Use `TinyTapeout/tt-gds-action/custom_gds@ttihp27a` with the matching top module, GDS, LEF and Verilog from the same completed local run and the same PDK. Then run `TinyTapeout/tt-gds-action/precheck@ttihp27a`. Keep the physical reports and run gate tests for that exact netlist. Custom packaging cannot correct physical errors or make timing violations acceptable.
