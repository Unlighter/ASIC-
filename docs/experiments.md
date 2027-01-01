# What can the released chip do with new programs?

The baseline is [v2.0.0](https://github.com/Unlighter/Signum/releases/tag/v2.0.0). The [experiment workflow](../.github/workflows/bench.yml) checks the hardware inputs, assembler, capture fixture, archive and selection rules before testing. The [baseline check](../tools/frozen.py) accounts for the name and comment changes described in [verification](verification.md). No changes to the memory size, pin assignments or instruction set enter the trial.

## A public draw, then ten transmitters

[Publish the rules](trial.md), wait for the [specified round](../evidence/round.json), then derive four choices and payloads. The [commit](https://github.com/Unlighter/Signum/commit/ed82cb9ae3ee892677b6134d812dc29196836eb4) is visible in a [workflow run](https://github.com/Unlighter/Signum/actions/runs/52630050177) started before the round. This makes the selection reproducible. It cannot prove when anyone first thought about a protocol.

![Actual RTL pin windows with decoder output](drawn-pins.svg)

Read the pin names at the left. Orange follows UIO0, amber follows UIO1 and white follows UIO2. Each panel has its own time scale. The labels below the waveform count clocks since launch, and the duration at the upper right covers the visible interval.

| Draw | Recovered data | Samples |
|---|---|---:|
| I²S | Left 0x8ec4, right 0xc33b | 287 |
| WS281x | RGB #1db2c7 and reset | 13,403 |
| Qi | Signal strength 126 and valid checksum | 5,353 |
| PS/2 | Byte 0xfc with valid parity and stop | 2,123 |

The four runs contain 21,166 samples. Six additional programs send DALI, NEC, RC5, DMX512, HDMI CEC and Clause 22 MDIO transactions. Across **65,124 samples** the [ten records](../evidence/trial.json) include clock rates, word counts, decoder results and hashes of UO, UIO data and output enables. Each image is loaded over SPI. Icarus runs both RTL and the archived functional gates. A [separate observer](../bench/observe.py) checks timing and payload. Sigrok decodes the resolved wires.

These are selected transmit transactions. For example, a PS/2 device sends two frames so the decoder sees an additional falling edge. Sigrok checks the first byte only. The independent observer checks both. The LED example omits the LEDs and power driver, and Qi omits the analog power link.

## Ask a live Modbus client

[The Linux test](../bench/modbus.py) connects libmodbus to the simulator over a pseudo-terminal. It uses RTU at 19,200 baud, 8N2 and a 768 kHz simulated clock. The harness corrupts a request, then sends the intact one. A receives bytes, B filters the CRC, C computes the response and D transmits it. The bad request gets no reply. A real FC03 client reads 0xb76e at register 0x1234 and zero at 0xa55a on unit 1. The value is the register address XOR 0xa55a.

The [recorded exchanges](../evidence/modbus.json) also run against the functional gates. In the studio, choose **Modbus · read 1234** to replay the captured inputs. All twelve new studio runs match the original output streams across **98,406 samples**, including high-impedance states via their enable bits. The [browser test](../bench/gallery.py) checks the binary SPI exports too.

## How far can the UART drift?

![Measured acceptance by bit period and initial skew](uart-margin.svg)

Each square represents one transmission. Orange means the receiver accepted the byte and white means it rejected it. The black dot marks the expected bit period with no start-bit adjustment. The right column gives the first and last accepted offsets in each row.

The sender transmits alternating bits, a stop bit and the next start edge. Change the first bit duration by −22 to +22 clocks, and the recurring period from 36 to 44 clocks. The nominal receiver uses 40 clocks per bit at 50 MHz. The [sweep](../evidence/margin.json) yields 188 accepts and 217 intentional rejects at the same 405 points on RTL and gates. At 40 clocks the contiguous window runs from −19 through +20. At zero skew the accepted periods are 39 through 42. This character and sample phase define the result. There is no analog noise model.

[Lean](../formal/Aperture.lean) checks the integer inequalities for the assumed sample schedule. The [fixture](../bench/margin.py) checks actual behavior at the pins. The proof does not derive that schedule from the entire ASIC.

## Processor lockstep

An [independent interpreter](../bench/lockstep.py) drives [one RTL engine](../bench/step.v) through a saturation test and 512 seeded program images. At each step, check 60 bits of visible effects before the rising edge and 199 bits of state after it. The [visit counts](../evidence/visits.json) cover 66,057 steps, all 32 opcode encodings including reserved values, all 16 ALU cases, 4,456 stalls and 757 timeouts. The model supplies the instruction and external grants. SRAM fetch, the SPI link and inter-station wiring are outside this comparison. The Verilator job saves raw coverage counters and an LCOV export.

## Power and activity

[OpenSTA reports](../evidence/power) from the [original flow](https://github.com/Unlighter/Signum/actions/runs/52585947932) estimate 12.554 mW at 1.20 V and 25 °C, 15.913 mW at the fast corner and 10.098 mW at the slow corner. The reports use estimated activity at 50 MHz and exclude board power. None is a silicon measurement.

A separate [experiment](../bench/power.py) replays two UART characters per active transmitter and counts rises on known functional-gate nets over 800 clocks. It joins 25,108 of 27,599 SPEF nets to the trace and sums grounded wire capacitance times 1.2 V squared per rise. The [energy per clock](../evidence/power/activity.json) is 8.3569 pJ with zero transmitters, 8.3992 pJ with one and 8.5416 pJ with four. It excludes unobserved nets, coupling, internal cell energy, leakage, pad loads and delay-dependent glitches. Do not add this partial estimate to the OpenSTA totals.

## Delayed gate replay

At the slow corner, can all four stations still drive two characters at the expected instants? The [replay](../bench/timing.py) serially uploads a short loop with the SPI interface. It measures two 0x55 characters per transmitter at 40 clocks per bit. At 50 MHz this is 1.25 Mbaud. All 802 observations match the expected data, direction and status. The 19 rising and falling transitions on UIO0 occur **3.999 to 4.061 ns** after their respective clock edges in this model.

The source is the final nominal-interconnect slow SDF (1.08 V, 125 °C) from [run 52585947932](https://github.com/Unlighter/Signum/actions/runs/52585947932). The importer reads 68,553 IOPATH entries across 25,039 instances, including the SRAMs. It takes the largest rising and falling delays for each output separately and checks the driver and net names of 50,120 interconnect sinks. It ignores the open outputs on 60 dummy clock loads. The resulting 75,223 delays use picosecond resolution and Verilog inertial semantics.

This reduction loses the individual input and condition dependence of cell paths. Timing checks, metastability and analog effects are outside the model. The official multi-corner static timing checks determine the clock claim. To regenerate the [compressed table](../evidence/slow.json.gz), extract the slow SDF under `runs/wokwi/final/sdf` from the GDS_logs artifact and run `python3 bench/timing.py --sdf PATH`. The program verifies the hashes of the original SDF and the reduced data.

## Reproduce

Install the [simulation dependencies](verification.md), Linux libmodbus5, sigrok-cli and a Chromium executable on PATH. Run from the repository root.

```sh
make bench
make bench-gates
make coverage
make delay
```

The first command includes the browser comparison. Gate replay fetches checksum-pinned IHP cell models. The coverage files are under `build/bench/lockstep/`. To re-extract the three original reports, download the GDS_logs artifact from the linked flow and run `python3 bench/power.py --logs GDS_logs.zip`. The importer verifies the artifact digest and release metrics before writing.
