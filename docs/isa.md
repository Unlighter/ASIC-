# Signum instruction set

[Hardware](../src/) · [Program the chip](architecture.md#program-the-chip) · [Assembler](../signum/asm.py) · [Verification](verification.md)

Four independent processors execute the same instruction set. Each station owns a pair of bidirectional pads. This guide describes the station programs and SPI commands. The [system guide](architecture.md) covers flash boot, receiver configuration and complete examples.

## Follow one byte

At 50 MHz, drive a 1.25 Mbaud 8N1 stream into UIO0. The same image uses 1 Mbaud at 40 MHz. Each station only touches its own two bidirectional pins. All four run concurrently.

| Engine | Program | Result |
|---|---|---|
| 0 | [Receiver](../signum/examples/uart.w) | Sample each data bit near its center. Reject a bad stop bit, record the cause and wait for idle. |
| 1 | [Transform](../signum/examples/filter.w) | XOR each accepted byte with 5A hex. |
| 2 | [SPI master](../signum/examples/spi.w) | Clock the result on UIO4, with UIO5 as SCK and UO3 high during the frame. |
| 3 | [Receipt](../signum/examples/receipt.w) | Accumulate the completed bytes modulo 256 and return that value to engine 0. |

In the [pin test](../signum/peers.py), an invalid 7E causes no write. The following 01 A7 FF 00 become 5B FD A5 5A. The host stops only engine 1 between frames and replaces XOR with complement. The next 06 becomes F9. The checksum still includes the earlier transaction history.

The four private 256 × 32 memories provide 1,024 instruction slots. Each program sees eight byte registers, a shift register, 32-bit polynomial and CRC registers, a marker output, a two-pin drive register, an exception record and local timers. The chosen next PC also addresses synchronous instruction memory. Ordinary instructions issue on consecutive clocks. Each directed ring link holds one byte. A full link must drain before another write. A stalled receiver never holds up the other processors' instruction clocks.

## Build and test

Install the [test tools](verification.md#reproduce-the-tests) and run the following commands at the repository root.

~~~sh
make test
make ihp
PYTHONPATH=tools python3 signum/driver.py signum/examples/uart.w signum/examples/filter.w signum/examples/spi.w signum/examples/receipt.w -o build/bridge.bin
~~~

Send each four-byte group of `build/bridge.bin` as a separate mode 0 transfer with at least six system clocks of CS high between frames. In the studio the corresponding preset is **UART → XOR → SPI**. This is a different program from the [full-duplex serial bridge](architecture.md#connect-uart-spi-and-ic-in-one-image).

For an individual program, use `PYTHONPATH=tools python3 signum/driver.py signum/examples/uart.w -o build/uart.bin`. This starts only the receiver. It will eventually time out waiting for its peer. To check acknowledgments on a physical host, pass a `tools/host.py` Port to `driver.apply` with the writes yielded by `driver.load`. Then apply command 40 hex with the desired engine mask.

## Pins and instructions

During host control, UI0–2 are MOSI, SCK and active-low CS. UO0 is MISO. UO1–4 normally carry the four markers. UO5 means any engine active, UO6 any handler active and UO7 a framing or CRC error in host-only mode. After flash boot UO7 stays high. Engine n owns UIO[2n] and UIO[2n+1]. The two synchronized local inputs are numbered 0 and 1. Inputs 2–7 select UI[3+n], shared UI7, previous marker, incoming valid, outgoing free and shift MSB. External inputs pass through two sampling registers. When the [two-bit receiver](architecture.md#configure-the-receiver) is enabled, events replace input 2. Hardware masks the output enables on D and UO4 shows the table bit.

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

The [stream compiler](../signum/stream.py) converts binary transition tables into station programs. A two-symbol arc uses one extra clock. No implicit wait separates rows. A blank symbol releases both pins. An error drives 10. UI7 arms the continuous stream. The first marker precedes the first symbol by one clock. Compile-time checks decode both paths of every row and reject all 315 altered fields in the test set. Pin simulations exercise a simultaneous Manchester encoder, NRZI encoder, bit stuffer and Manchester decoder.

## Read an I²C register without publishing a partial response

Connect SDA to UIO0 and SCL to UIO1. Both require external pull-ups to the board I/O voltage. Use level translation when needed. The [generator](../signum/read_register.py) supports a seven-bit target, an eight-bit register and one to four result bytes. The clock delays target operation below 400 kHz with a 40 or 50 MHz system clock. Check rise times on the actual board.

```sh
mkdir -p build
python3 signum/read_register.py 0x52 0x37 4 --forward > build/register.w
PYTHONPATH=tools python3 signum/driver.py build/register.w signum/examples/collect.w -o build/register.bin
```

This starts engines A and B. A writes A4 and 37 hex, issues a repeated START and writes A5. It receives four bytes, ACKs the first three, NACKs the fourth and sends STOP. Only after both lines return high does it set r6 to four and send the result to B. Read B's r6 with command 16 hex and argument 6. When the low byte is four, read arguments 0 through 3 to retrieve the bytes in order. A alone can read without forwarding by omitting `--forward` and the second program.

On a NACK, A attempts STOP and reports cause 41 hex. Its r7 distinguishes the write address, pointer and read address as 1, 2 and 3. A line held low during a transmitted one trips the expected-level check (03). A clock wait that exceeds 4,096 attempts trips a deadline (8E). These faults release the pins. A host can restart just A after a failed read. B remains waiting for a valid result. Forwarding after STOP uses separately bounded byte transfers. A stalled consumer can receive a prefix, so check B's count before using its registers. The example assumes a single controller.

The [pin test](../signum/bus.py) emulates an external open-drain target. It stretches a clock by 137 ticks, rejects each of the three address or pointer bytes in turn, forces a collision and holds SCL low. The sixth attempt delivers 80 00 FF 4B hex. Both engines expose valid counts only after the successful exchange.

### A proof about the assembled program

`make proof` builds the [open-drain theorem](../formal/Drain.lean) against the extracted engine and the exact 201-word reader. Lean checks both arms of every conditional drive. Starting with cleared output data bits, any finite sequence of fetches from the verified image leaves both data bits zero at every observation and in the final state. The output enables can pull either wire low or release it. This property permits arbitrary timing, faults and sensor inputs. Four negative controls exercise immediate, indirect and conditional high drives.

To check a modified image after the proof build, run `python3 signum/certify.py build/register.w > build/Custom.lean` followed by `LEAN_PATH=build lean -j2 -s 65536 -DwarningAsError=true build/Custom.lean`. Register-driven output is conservatively rejected. This argument requires correct instruction fetch and reset. It excludes the SRAM, external pulls, legal I²C sequencing and progress. Those last two behaviors are exercised in simulation.

## Two wire formats at once

At a nominal 24.576 MHz the [S/PDIF generator](../signum/spdif.py) produces a 48 kHz stereo digital silence test block. Four clocks make a half bit. The spare instruction slots between transitions select preambles, maintain counters and set the channel status frequency code. A second engine [polls a 16-bit controller](../signum/examples/controller.w) over latch, clock and active-low data. A third engine accepts both bytes. The receiver test checks 192 stereo frames, parity, all midpoint transitions, channel status, the start of the following block, latch width and sixteen clock pulses. Simulation rounds the nominal clock period to 40,690 ps.

```sh
mkdir -p build
python3 signum/spdif.py > build/silence.w
printf 'delay 3000\nrecv r0 4096\nrecv r1 4096\nhalt\n' > build/capture.w
PYTHONPATH=tools python3 signum/driver.py build/silence.w signum/examples/controller.w build/capture.w -o build/dual.bin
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

[Lean source](../formal/Engine.lean) describes an independent instruction step. The [extractor](../formal/processor.py) checks the port list and accounts for every flop of the flattened engine. It translates Yosys gates to bit-vector functions. Lean checks all 199 state bits and 139 observable output bits with arbitrary 83-bit input words and arbitrary initial state. Function equality then gives identical outputs and final state for every finite input sequence. This includes illegal words, timeouts, stalls, priorities, byte registers, CRC and drive enables. The generated theorem prints its axioms, including Lean's native Boolean reduction.

[Separate SAT checks](../signum/v2/check.py) exercise fault handling, station ownership, ring flow, group start and stop, the host CRC and the programmable receiver. The station harness assumes legal group control signals. SRAM read data is arbitrary. Each of 32 deliberate changes must produce a counterexample. See the [verification scope](verification.md#proof-boundaries) for the assumptions and negative controls.
