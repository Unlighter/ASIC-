# Rivet Weave

[Architecture sources](../weave/) · [Pin tests, proofs and FPGA route](https://github.com/Unlighter/ASIC-/actions/runs/52228688631) · [50 MHz Tiny Tapeout build](https://github.com/Unlighter/ASIC-/actions/runs/52228688615) · [Relay release](physical.md)

Weave trades the dedicated links and waveform recorder for four equal processors. It is an alternative target. The released Relay layout has its own instruction set. Loading a Weave image into Relay will not turn it into a four-engine machine.

## Follow one byte

At 50 MHz, drive a 1.25 Mbaud 8N1 stream into UIO0. The same image uses 1 Mbaud at 40 MHz. Each station only touches its own two bidirectional pins. All four run concurrently.

| Engine | Program | Result |
|---|---|---|
| 0 | [Receiver](../weave/examples/uart.w) | Sample each data bit near its center. Reject a bad stop bit, record the cause and wait for idle. |
| 1 | [Transform](../weave/examples/filter.w) | XOR each accepted byte with 5A hex. |
| 2 | [SPI master](../weave/examples/spi.w) | Clock the result on UIO4, with UIO5 as SCK and UO3 high during the frame. |
| 3 | [Receipt](../weave/examples/receipt.w) | Accumulate the completed bytes modulo 256 and return that value to engine 0. |

In the [pin test](../weave/peers.py), an invalid 7E causes no write. The following 01 A7 FF 00 become 5B FD A5 5A. The host stops only engine 1 between frames and replaces XOR with complement. The next 06 becomes F9. The checksum still includes the earlier transaction history.

The four private 256 × 32 memories provide 1,024 instruction slots. Each program sees eight byte registers, a shift register, 32-bit polynomial and CRC registers, a marker output, a two-pin drive register, an exception record and local timers. The chosen next PC also addresses synchronous instruction memory. Ordinary instructions issue on consecutive clocks. Each directed ring link holds one byte. A full link must drain before another write. A stalled receiver never holds up the other processors' instruction clocks.

## Build and test

Run from the repository root. Use Python 3.11 or later, the repository's cocotb requirements, Icarus, Verilator, Yosys 0.52 and Lean 4.19.0. The FPGA experiment also needs nextpnr-ecp5 and ECP5 synthesis libraries.

```sh
make -f weave/Makefile check
make -f weave/Makefile pins
make -f weave/Makefile ihp
make -f weave/Makefile proof
make -f weave/Makefile fpga
```

The first target creates `build/weave/bridge.bin`. Each four-byte group is a separate mode 0 transfer with a CS-high interval. The IHP run downloads two functional models pinned by digest. The FPGA route uses the board-neutral wrapper, seed 17, ECP5-25K and CABGA381. The reported 49.42 MHz estimate at a 40 MHz target uses four DP16KD blocks and 1,154 flip-flops. Neither pin assignments nor board-level timing are qualified.

For an individual program, use `PYTHONPATH=tools python3 weave/driver.py weave/examples/uart.w -o build/uart.bin`. This starts only the receiver. It will eventually time out waiting for its peer. To check acknowledgments on a physical host, pass a `tools/host.py` Port to `driver.apply` with the writes yielded by `driver.load`. Then apply command 40 hex with the desired engine mask.

## Pins and instructions

UI0–2 are MOSI, SCK and active-low CS. UO0 is MISO. UO1–4 are the four markers. UO5 means any engine active, UO6 any handler active and UO7 the last host packet failed framing or CRC. Engine n owns UIO[2n] and UIO[2n+1]. The two synchronized local inputs are numbered 0 and 1. Inputs 2–7 select UI[3+n], shared UI7, previous marker, incoming valid, outgoing free and shift MSB. External inputs pass through two sampling registers.

The assembler accepts decimal or 0x-prefixed constants, labels, `#` comments, `.entry` and `.trap`. A pad literal gives the high pin first. Each digit is 0, 1 or z. Register-form drive uses bits 3–2 for enables and 1–0 for levels. Words use a five-bit opcode in 31–27, a register or pin number in 26–24, and fields specific to the operation. Immediate bytes occupy 7–0. A single branch target occupies 15–8.

| Opcode | Assembly | Effect |
|---|---|---|
| 0–4 | halt, li, addi, xori, andi | Stop and release pins, or update an eight-bit register |
| 5 | mov, add, sub, xor, and, or, shl, shr, swap, lt, eq, rol, ror, fold, reverse, not | Destination and source registers. Unary functions ignore the second value. |
| 6–7 | read r0 cause, drive z1, drive r3 | Read inputs, shift, cause, epc, errors, pads, handling or crc0–3. Set both pins atomically. |
| 8–11 | jump, jz, jnz, djnz, bit | Branch unconditionally, on zero, nonzero, a decremented byte or an indexed bit |
| 12–15 | recv r0 32, send r0 32, wait 0 1 32, delay 32 | Bounded transfer, pin wait or exact delay. Durations span 1–4,096 clocks inclusive. |
| 16–19 | poly, seed, load_shift, mark | Append a byte to the polynomial or accumulator, copy a register to shift or set the one-bit marker |
| 20–23 | edge, sample, transmit, shiftout | Choose two pad states and two branch targets by one sampled bit. Optional shift and CRC update. |
| 24–27 | alarm 9, recover idle, fork 0 a b, expect 0 1 | Explicit exception, rearm and jump, conditional fork or pin assertion |
| 28–30 | stage 8, handoff 8, msb r0 0 | Append a peer word, start a complete granted image or shift a pin into the low bit |
| 31 | Reserved | Fault |

For example, `sample 2 00 01 low high` mirrors input 2 to the low output, drives the other low, shifts the input into the register, folds the bit into CRC and selects the successor in one clock. Edge instructions encode actions for zero and one at 23–20 and 19–16, with successors at 15–8 and 7–0. `edge` leaves shift and CRC unchanged. `transmit` folds the low output while shifting left. `shiftout` only shifts left. `.poly` and `.seed` take 32-bit literals and expand into four byte operations each. CRC feedback is MSB first. The CRC-32 test reverses the reflected Ethernet bit ordering and checks against zlib.

The [stream compiler](../weave/stream.py) consumes the same binary transition tables as Relay. A two-symbol arc uses one extra clock. No implicit wait separates rows. A blank symbol releases both pins. An error drives 10. UI7 arms the continuous stream. The first marker precedes the first symbol by one clock. Compile-time checks decode both paths of every row and reject all 315 altered fields in the test set. Pin simulations exercise a simultaneous Manchester encoder, NRZI encoder, bit stuffer and Manchester decoder.

## Read an I²C register without publishing a partial response

Connect SDA to UIO0 and SCL to UIO1. Both require external pull-ups to the board I/O voltage. Use level translation when needed. The [generator](../weave/read_register.py) supports a seven-bit target, an eight-bit register and one to four result bytes. The clock delays target operation below 400 kHz with a 40 or 50 MHz system clock. Check rise times on the actual board.

```sh
mkdir -p build
python3 weave/read_register.py 0x52 0x37 4 --forward > build/register.w
PYTHONPATH=tools python3 weave/driver.py build/register.w weave/examples/collect.w -o build/register.bin
```

This starts engines A and B. A writes A4 and 37 hex, issues a repeated START and writes A5. It receives four bytes, ACKs the first three, NACKs the fourth and sends STOP. Only after both lines return high does it set r6 to four and send the result to B. Read B's r6 with command 16 hex and argument 6. When the low byte is four, read arguments 0 through 3 to retrieve the bytes in order. A alone can read without forwarding by omitting `--forward` and the second program.

On a NACK, A attempts STOP and reports cause 41 hex. Its r7 distinguishes the write address, pointer and read address as 1, 2 and 3. A line held low during a transmitted one trips the expected-level check (03). A clock wait that exceeds 4,096 attempts trips a deadline (8E). These faults release the pins. A host can restart just A after a failed read. B remains waiting for a valid result. Forwarding after STOP uses separately bounded byte transfers. A stalled consumer can receive a prefix, so check B's count before using its registers. The example assumes a single controller.

The [pin test](../weave/bus.py) emulates an external open-drain target. It stretches a clock by 137 ticks, rejects each of the three address or pointer bytes in turn, forces a collision and holds SCL low. The sixth attempt delivers 80 00 FF 4B hex. Both engines expose valid counts only after the successful exchange.

### A proof about the assembled program

`make -f weave/Makefile proof` builds the [open-drain theorem](../weave/Drain.lean) against the extracted engine and the exact 201-word reader. Lean checks both arms of every conditional drive. Starting with cleared output data bits, any finite sequence of fetches from the verified image leaves both data bits zero at every observation and in the final state. The output enables can pull either wire low or release it. This property permits arbitrary timing, faults and sensor inputs. Four negative controls exercise immediate, indirect and conditional high drives.

To check a modified image after the proof build, run `python3 weave/certify.py build/register.w > build/Custom.lean` followed by `LEAN_PATH=build lean -j2 -s 65536 -DwarningAsError=true build/Custom.lean`. Register-driven output is conservatively rejected. This argument requires correct instruction fetch and reset. It excludes the SRAM, external pulls, legal I²C sequencing and progress. Those last two behaviors are exercised in simulation.

## Two wire formats at once

At a nominal 24.576 MHz the [S/PDIF generator](../weave/spdif.py) produces a 48 kHz stereo digital silence test block. Four clocks make a half bit. The spare instruction slots between transitions select preambles, maintain counters and set the channel status frequency code. A second engine [polls a 16-bit controller](../weave/examples/controller.w) over latch, clock and active-low data. A third engine accepts both bytes. The receiver test checks 192 stereo frames, parity, all midpoint transitions, channel status, the start of the following block, latch width and sixteen clock pulses. Simulation rounds the nominal clock period to 40,690 ps.

```sh
mkdir -p build
python3 weave/spdif.py > build/silence.w
printf 'delay 3000\nrecv r0 4096\nrecv r1 4096\nhalt\n' > build/capture.w
PYTHONPATH=tools python3 weave/driver.py build/silence.w weave/examples/controller.w build/capture.w -o build/dual.bin
```

The capture program stops after one poll. The controller retries when its consumer stops draining. The serial test source carries only zero-valued samples. No optical driver, audio converter or physical controller is included.

## Faults and replacement

The final allowed attempt can succeed. A miss on that attempt records the PC and cause, increments a saturating error byte and releases both pins and the marker. A valid handler starts immediately. A fault inside a handler, a disabled vector (255), or an unloaded vector stops the processor. `recover` rearms the handler. An image shorter than 256 words faults if execution falls off its end. A full image wraps at 255.

| Cause | Meaning |
|---|---|
| 01, 02, 03 | Unloaded PC, reserved instruction, failed expect |
| 8C, 8D, 8E | Receive, send or pin deadline |
| 9C, 9D | Peer upload or launch deadline |
| User byte | Explicit alarm. Choose distinct values if diagnosis matters. |

Commands use the existing 32-bit host envelope and CRC-8. The reply occupies the first 16 bits of the next transaction. A successful write returns 5A followed by the command byte. Invalid local and group commands return E001 and E040. A bad frame returns E0FF. All numbers in the next table are hexadecimal.

| Command | Operation |
|---|---|
| n0 | Active, handling, half-word, granted, input valid, output free, marker, error present, then PC |
| n1, n2, n3 | Clear stopped image, stage low half, append upper half and advance length |
| n4, n5 | Set vector and entry as a byte pair, read length |
| n6, n7 | Read shift and selected register, read cause and saved PC |
| n8, n9, nA | Read CRC low, CRC high, error count and drive bits |
| nB | Grant the previous engine an exact word count in an empty stopped bank |
| 40, 41 | Start or stop a nonzero engine mask. A start is rejected unless all selected engines are ready. |
| 42, 43 | Flush queues while idle, read four masks in order of full, handling, ready, active |

The producer stages r3:r2:r1:r0, most significant byte first in that notation. Handoff succeeds only at the granted length. A host command wins arbitration on its commit clock. Stopping a partly uploaded granted engine clears its length. Restart clears registers, pads, errors and CRC. Stopping an engine leaves data already in a ring slot intact. Drain or flush before reusing links for unrelated traffic. There is no preemption of a nonblocking infinite loop beyond the host stop command.

## What is proved

[Lean source](../weave/Engine.lean) describes an independent instruction step. The [extractor](../formal/processor.py) checks the port list and accounts for every flop of the flattened engine. It translates Yosys gates to bit-vector functions. Lean checks all 199 state bits and 139 observable output bits with arbitrary 83-bit input words and arbitrary initial state. Function equality then gives identical outputs and final state for every finite input sequence. This includes illegal words, timeouts, stalls, priorities, byte registers, CRC and drive enables. The generated theorem prints its axioms, including Lean's native Boolean reduction.

[Separate SAT checks](../weave/prove.py) cover the fault paths, loader ownership, ring flow, group start, stop and host CRC. The station harness assumes legal top-level group control signals. SRAM read data is arbitrary. Eighteen deliberate faults must produce counterexamples. These checks do not prove the SRAM timing model, the compiler, the complete SPI link over all traces or physical timing.

## Physical results at 50 MHz

[Source for this layout](https://github.com/Unlighter/ASIC-/tree/21c9e94ddaab0648345197d7eee307588bb2451e) · [Build and checks](https://github.com/Unlighter/ASIC-/actions/runs/52228688615) · [Layout and reports](../weave/Weave-CMOS5L.zip) · [Receipt](../weave/receipt.json) · [Weave pin guide](../weave/info.md)

All [ten prechecks](https://github.com/Unlighter/ASIC-/actions/runs/52228688615/job/161545851701) and [eight functional gate tests](https://github.com/Unlighter/ASIC-/actions/runs/52228688615/job/161545851587) passed without skips. Seven tests use a 20 ns clock. The S/PDIF and controller test uses 40,690 ps. The gate suite loads all four memories to capacity, checks isolation and delegated startup, switches a live bridge, exercises four simultaneous wire encodings, verifies CRC, decodes a complete digital audio block and tests I²C recovery.

The [separate workflow](../.github/workflows/weave-tile.yml) runs `python3 weave/tile.py --fast` in a disposable checkout and uses the standard Tiny Tapeout ttihp27a action. The clock period is 20 ns. The 8×4 IHP SG13CMOS5L tile measures 1,724.16 × 710.64 µm. The flow reports 17,943 standard cells, 231,407 µm² of standard cells and 197,954 µm² of SRAM. The default project at the repository root still describes Relay.

| Nominal interconnect corner | Worst setup | Worst hold |
|---|---:|---:|
| Slow, 1.08 V, 125 °C | +1.103 ns | +0.649 ns |
| Typical, 1.20 V, 25 °C | +8.274 ns | +0.346 ns |
| Fast, 1.32 V, −40 °C | +10.669 ns | +0.171 ns |

The flow reported zero KLayout DRC, LVS, routing, antenna, slew, capacitance and fanout violations. Magic DRC is disabled for the SRAM layout. The checks use the template I/O constraints. These measurements describe the routed digital design. They do not characterize the package, asynchronous input reliability or the electrical performance of the board.

### What changed during layout

An earlier floorplan lost contact with the SRAM supplies. The [grid generator](../weave/grid.py) now aligns the Metal4 stripes with the SRAM pins. The [OpenROAD configuration](../weave/grid.tcl) extends the actual metal at PDN generation time, before routing. Separate contacts enter the array and periphery from opposite edges to avoid the central obstruction. Short local feeds stay internal. Eighteen continuous trunks on each rail are exposed to the shuttle. OpenROAD's final IR report confirms that all shapes on each supply are connected. Its estimated worst drops are 0.528 mV on VPWR and 0.506 mV on VGND at typical conditions. These estimates use the tile-level power model and omit the upstream supply network.

The [geometry checker](../weave/contacts.py) compares the 36 external rectangles with both pin markers and drawn Metal4. It also walks the four transformed SRAM instances in the GDS. For each of 144 VSS, 144 VDD and 128 VDDARRAY ports, it checks the label, assigned column and at least 8.399 µm² of contact between top-level and internal Metal4. The checker rejects the earlier layout with short external power pins.

At 50 MHz, a first attempt missed hold by 54 ps at the fast corner. Isolating the SRAM input and output loads with explicit drivers cleared electrical violations. Aggressive buffering then lengthened the shared clock path and a peer write path. Increasing the clock and signal segment lengths cleared the remaining timing violations without changing the clock period.

## Reproduce the layout checks

Install Python 3.11 or later and use an independently trusted Git revision. The [archive checker](../weave/archive.py) verifies the source hashes and build identity, checks the physical metrics, reads the actual JUnit records, then checks the GDS and LEF shapes. It works without network access once gdstk is installed.

```sh
python3 -m pip install gdstk==1.0.3 numpy
python3 weave/archive.py
python3 tools/layout.py --weave
python3 test/layout_check.py --weave
```

Open `build/layout/weave/Weave-Layout.html` offline. Select **Array power** to inspect the upper edge of an SRAM or **SRAM edge** to see the routing at the inner face of a reflected macro. The matching `Weave.glb` uses EXT_mesh_gpu_instancing. Both files reproduce all 3,984,085 rectangle fragments from the four metal and three via drawing layers to the nearest nanometre. Heights and thicknesses are illustrative. With Playwright, Chromium and FFmpeg installed, run `python3 tools/layout_tour.py --weave` to render the silent 24-second tour.

To repeat the I²C fault test on the archived netlist, install Icarus, Make, curl and the dependencies in `test/requirements.txt`, then run `python3 weave/replay.py`. This downloads digest-pinned IHP models and runs a functional simulation. Icarus does not implement the timing checks on delayed inputs in the cell models. The replay uses the direct inputs. It does not apply SDF or SPEF delays.

For a fresh build of the archive from the four original GitHub artifacts, run the following from this checkout in a disposable directory. Supply the unmodified downloaded ZIPs in the order shown. The packer regenerates the physical inputs, compares them byte for byte with the submitted files and verifies the reports before replacing the local archive.

```sh
python3 weave/archive.py --pack tt_submission.zip precheck_reports.zip gatelevel_test_results.zip GDS_logs.zip
```
