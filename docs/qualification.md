# Gate-level regression

The [current four-memory layout](signum65.md) passed [33 of 33 gate tests](../evidence/signum65/gates.xml) in Tiny Tapeout build #28.

The [archived 65 MHz build #23](65mhz.md) passed [all 33 official gate cases](../evidence/65mhz-clean/gates.xml) with zero skips. The [earlier 65 MHz layout A](65mhz-a.md) also [passed all 33](../evidence/65mhz/gates.xml). The original 50 and 60 MHz netlists passed all 33 in local replays. Each test uses the external pins and a program loaded over SPI or flash. The 50 and 60 MHz Tiny Tapeout jobs ran 13 of those tests. Their archived XML and the v2.0.0 hardware inputs remain unchanged.

| Chip | Original action | Expanded functional replay |
|---|---|---|
| 50 MHz release | [13 passed](https://github.com/Unlighter/Signum/actions/runs/52585947932) | [33 passed, 0 skipped](../evidence/qualification/50.xml) |
| 60 MHz portrait | [13 passed](../evidence/60mhz/gates.xml) | [33 passed, 0 skipped](../evidence/qualification/60.xml) |

## What the tests exercise

| Cases | Failure the test would detect |
|---:|---|
| [7 station and peer cases](../signum/peers.py) | Incomplete SRAM addressing, isolation errors, failed delegation, incorrect bridge, coding, CRC or continuous audio output |
| [1 I²C case](../signum/bus.py) | Publishing a partial register read after a NACK, collision or stuck line |
| [5 link cases](../signum/v2/links.py) | Unchecked flash startup, frame acceptance errors, wrong receiver table behavior or incorrect full-speed or low-speed USB token replies |
| [10 transmitter cases](../test/qualification.py) | Wrong output data, enable, marker, duration or decoded payload on PS/2, I²S, WS281x, Qi, NEC, RC-5, DALI, DMX512, HDMI-CEC or MDIO |
| 2 Modbus RTU cases | A wrong FC03 reply or an early response to a corrupt request before a valid retry |
| 8 boundary cases | Active outputs after reset, execution of unverified flash bytes, loss or reordering under backpressure, skew across four 1 Mbaud UARTs, partial group launch, pin contention, stale grant or stale mail |

The ten transmitters replay the [frozen experiment](trial.md) payloads against their recorded SHA-256 values and a separate [edge decoder](../bench/observe.py). The runs cover specific transactions. The four-UART case compares every sampled data bit and output enable to a separate expected stream on each pair. The interrupted boot test resets the chip with twelve flash checksum bits outstanding. It checks the outputs throughout the read and verifies that no partial program remains launchable.

## Repeat the tests

Use the [current source instructions](../README.md#test-the-current-design) to run all 33 cases against the artwork-free RTL. Check the archived gate results for build #23 with `python3 bench/clean65.py` from `main`. The commands below replay the two earlier layouts.

Install the [verification prerequisites](verification.md), Icarus Verilog, curl and gdstk 1.0.3. The recorded runs used Icarus 12 and cocotb 2.0.1. From the repository root run

```sh
python3 bench/qualify.py --reports
python3 bench/qualify.py 50
python3 bench/qualify.py 60
```

The first command only verifies report structure. The others simulate the chip. Allow about 100 minutes per replay on a single CPU core. The [runner](../bench/qualify.py) checks the archive digest, uses the shipped gate netlist and SRAM models, and downloads hash-checked cell models from the corresponding PDK revision. Icarus runs functional cells with timing checks removed. A pinless stub represents the drawing. XML files in `build/qualify/<MHz>/` must contain exactly the expected 33 unique names, positive simulation time and no failure, error or skip. Interfaces keep their specified clocks, including USB at 24 or 48 MHz and Ethernet at 50 MHz. Timing closure is checked separately.

## Same 60 MHz layout, different transition limit

The original portrait has no maximum transition override. To measure how much that choice matters, the [diagnostic](../bench/transition.py) reads its extracted SPEF, the routed netlist and the [original signoff constraints](../evidence/qualification/portrait.sdc). It then changes only the maximum transition to 0.75 ns in memory, without changing placement, buffering, clock or parasitics. No new route is produced.

| Corner | Library limits | 0.75 ns limit | Largest reported transition |
|---|---:|---:|---:|
| Fast | 0 | 3 | 0.923 ns |
| Typical | 0 | 19 | 1.305 ns |
| Slow | 0 | 433 | 1.916 ns |

Run `python3 bench/transition.py` with OpenSTA 2.0.17 on PATH. It downloads six digest-checked Liberty files from the original IHP PDK revision and writes per-corner reports in `build/transition`. The fast corner uses the −55 °C SRAM model with −40 °C standard cells. The script accepts only the expected warning for the pinless artwork. This standalone OpenSTA version differs from the official flow. Its slow setup estimate is +2.143 ns, versus +2.182 ns in the official report. Compare both columns within this diagnostic. Use the [official action](60mhz.md) for signoff.
