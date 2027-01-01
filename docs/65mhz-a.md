# Earlier 65 MHz trials A and B

**Historical results.** [Build #23](65mhz.md) cleared the transition violations under the same signoff constraints. This page preserves the original comparison and commands for reproducing the failures.

[Exact source](https://github.com/Unlighter/Signum/tree/9431e8e3bfde1cb3569b394851a5877eef501f1c) · [Official run](https://github.com/Unlighter/Signum/actions/runs/52744175786) · [Original Tiny Tapeout ZIP](../evidence/65mhz/tt_submission.zip) · [Open the 3D die](https://gds-viewer.tinytapeout.com/?model=https://raw.githubusercontent.com/Unlighter/Signum/main/evidence/65mhz/Signum.oas&pdk=ihp-sg13cmos5l)

**65 MHz meets setup and hold at all three reported corners. The transition check remains open.** The 15.384 ns build has +1.968 ns worst setup and +0.174 ns worst hold. The slow corner flags 23 pins on 12 nets. That includes two SRAM address inputs with tighter limits than the global 0.75 ns setting.

## Which layout to inspect

| Layout | Setup | Hold | Slew · fast / typical / slow | Worst fanout / capacitance counts | Nominal estimated core power |
|---|---:|---:|---:|---:|---:|
| [60 MHz portrait](60mhz.md) | +2.182 ns | +0.045 ns | 0 / 0 / 0 under library defaults | 0 / 0 | 15.377 mW |
| [65 MHz A · reference](https://github.com/Unlighter/Signum/actions/runs/52744175786) | +1.968 ns | +0.174 ns | 2 / 8 / 23 | 0 / 0 | 16.782 mW |
| [65 MHz B](https://github.com/Unlighter/Signum/actions/runs/52762798570) | +1.073 ns | +0.228 ns | 3 / 9 / 87 | 0 / 0 | 16.708 mW |

Both 65 MHz runs used Tiny Tapeout’s [ttihp27a workflow](https://github.com/Unlighter/Signum/blob/9431e8e3bfde1cb3569b394851a5877eef501f1c/.github/workflows/gds.yaml), IHP SG13CMOS5L, 0.25 ns clock uncertainty, maximum fanout 10 and maximum transition 0.75 ns. These are post-route estimates. Neither silicon frequency nor board power has been measured.

Only [src/config.json changed between A and B](https://github.com/Unlighter/Signum/compare/9431e8e3bfde1cb3569b394851a5877eef501f1c...83e1089a54efd769bca8c242dcafc018a7717049). A uses 46% target placement density, shorter wire limits, 36% slew repair margins and 0.26/0.30 ns placement and global routing hold targets. B uses 44% density, longer wire limits, 20/24% slew repair margins and 0.23/0.27 ns hold targets. The setup repair targets are 4.5 and 3.8 ns respectively. These guide optimization. The final timing checks use the same clock and uncertainty.

B has 54 ps more hold margin. A improves hold by 129 ps over the 60 MHz portrait while leaving 895 ps more setup margin and 64 fewer slow-corner violations than B. A is the reference archive for subsequent electrical checks. **Use commit 9431e8e for A.** The experiment branch tip is B. The [v2.0.0 tag](https://github.com/Unlighter/Signum/tree/v2.0.0) preserves the 50 MHz design for the [post-release trials](experiments.md). The repository root now contains [build #28](signum65.md).

## What the official flow checked

[Precheck results](../evidence/65mhz/precheck.xml) · [Gate results](../evidence/65mhz/gates.xml) · [Resolved constraints](../evidence/65mhz/resolved.sdc) · [Timing summary](../evidence/65mhz/summary.rpt) · [Artifact IDs and digests](../evidence/65mhz/origin.json) · [Checksums](../evidence/65mhz/SHA256SUMS)

Both 65 MHz runs passed GDS, 10/10 prechecks and 33/33 functional gate cases. The [33 gate cases](qualification.md) include ten independent transmitter checks, a correct Modbus read, a bad CRC and retry, and eight boundary cases in addition to the original 13. Some interfaces require their own clocks. USB runs at 24 or 48 MHz, Ethernet at 50 MHz and the waveform examples use their selected rates. The 65 MHz target applies to static timing and the tests using a 15,384 ps period. A passing functional test does not measure propagation delay.

| Report | Setup | Hold | Largest flagged slew | Flagged pins / distinct nets |
|---|---:|---:|---:|---:|
| [Fast · 1.32 V · −40 °C](../evidence/65mhz/nom_fast_1p32V_m40C-checks.rpt) | +7.4355 ns | +0.1743 ns | 0.8615 ns | 2 / 2 |
| [Typical · 1.20 V · 25 °C](../evidence/65mhz/nom_typ_1p20V_25C-checks.rpt) | +6.6493 ns | +0.3349 ns | 1.0273 ns | 8 / 4 |
| [Slow · 1.08 V · 125 °C](../evidence/65mhz/nom_slow_1p08V_125C-checks.rpt) | +1.9677 ns | +0.2155 ns | 1.5057 ns | 23 / 12 |

The fast SRAM model uses −55 °C. Counts can overlap between corners. Final route, KLayout DRC, LVS, antenna, power grid, setup, hold, fanout and capacitance checks all report zero violations. The only [disconnected power-pin entry](../evidence/65mhz/full_disconnected_pins_table.txt) is the deliberately pinless portrait. The geometry audit checks 416 SRAM contacts and 36 full-height supply ports. Both the GDS and OASIS match the 1,837-rectangle Metal2 stencil exactly in the reserved window. Confirm the rights to the supplied character artwork before any submission or fabrication.

## Where the slow edges are

The [pin list](../evidence/65mhz/slew.csv) joins each violation to its driver using the extracted nominal SPEF. Four of the worst pins share one net. The inserted hold delay cell `hold11801` drives `net11800` from station D’s program counter bit 7. The slowest sink, `_23942_/A`, reaches 1.505744 ns. The two SRAM pins on station C, `A_ADDR[0]` and `A_ADDR[5]`, reach 0.705450 and 0.637791 ns against 0.595200 ns. The other 21 slow-corner violations use the 0.75 ns global limit.

The [later trials](65mhz.md#how-the-layout-changed) tested targeted buffers and a different placement at the same frequency.

## Reproduce the audit

Use Python 3.11 with gdstk 1.0.3 and NumPy from the repository root on main. The first command checks the saved results, identity, supplies and geometry. The next two regenerate and compare the pin list.

```sh
python3 bench/clock65.py
python3 bench/slew.py
cmp build/bench/slew.csv evidence/65mhz/slew.csv
```

For a strict acceptance check use `python3 bench/clock65.py --require-clean-slew`. It exits nonzero on this archive. To run the delay experiment, install Icarus Verilog and curl as described in the [verification guide](verification.md).

```sh
python3 bench/timing.py --65mhz
```

The reduced slow-corner model takes maximum rise and fall delays per output and the individual routed delays to each sink. The test programs four transmitters with the same alternating bit stream, checks all four outputs and enables for 802 samples, and measures [19 output transitions on UIO0](../evidence/65mhz/edges.txt). All samples matched. The 19 delays ranged from 4.667 to 4.720 ns. This is a propagation diagnostic. It omits conditional timing checks and analog behavior.

For a separate same-tool comparison, run `python3 bench/transition.py` and `python3 bench/transition.py --65mhz` with OpenSTA 2.0.17. At 0.75 ns this diagnostic reports 3 / 19 / 433 pins on the 60 MHz portrait and 1 / 10 / 55 on A. Its handling of library limits and delay calculations differs from the official flow. Use the official reports above for the build verdict.

To regenerate the physical design, check out the exact A commit in a fork with Actions enabled and dispatch the **gds** workflow there. It runs GDS, precheck and functional gate simulation. A fresh toolchain or placement can change the result. The archived ZIP preserves the exact run.

## Inspect the routed layout offline

```sh
python3 tools/layout.py --65mhz
python3 test/layout_check.py --65mhz
```

Open `build/layout/portrait65/Portrait65-Layout.html` in a recent Chromium browser. Choose **Portrait** to isolate the center Metal2 artwork, or click the overview to examine another area. The GLB in the same directory uses GPU instancing. Both files reconstruct 4,523,984 rectangles to the nearest nanometer from the four metal and three via drawing layers. The vertical layer spacing is for display. It does not represent process thickness.

## Acceptance criteria for further 65 MHz builds

A successful Tiny Tapeout job can still report electrical violations. The [electrical limits workflow](../.github/workflows/limits.yml) runs after successful GDS jobs on `experiment/65mhz-*` branches. Its summary lists the result for every corner. It has read-only access and runs the reviewer from the default branch. It reads the build artifacts as data.

To check an individual run while its artifacts remain available, use an authenticated GitHub CLI with Actions read access and the Python prerequisites above. For example, this command should reject layout A with 23 slow-corner slew violations.

```sh
python3 bench/accept65.py 52744175786 9431e8e3bfde1cb3569b394851a5877eef501f1c
```

The checker verifies GitHub artifact digests, run identity, hardware sources, PDK, signoff conditions and resolved SDC commands against the reference. It requires positive setup and hold margins, zero slew, capacitance and fanout violations at **each** of the three corners, the physical checks, ten prechecks and all 33 functional gate cases. It also compares the three detailed electrical reports to the summary metrics.
