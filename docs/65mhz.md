# Signum at 65 MHz · archived build #23

[Source for build #23](https://github.com/Unlighter/Signum/tree/af05833730e8fecdb517eb91329c4edd82a98581) · [Tiny Tapeout run](https://github.com/Unlighter/Signum/actions/runs/52841619754) · [Unmodified submission ZIP](../evidence/65mhz-clean/tt_submission.zip) · [Explore in 3D](https://gds-viewer.tinytapeout.com/?model=https://raw.githubusercontent.com/Unlighter/Signum/main/evidence/65mhz-clean/Signum.oas&pdk=ihp-sg13cmos5l)

**Build #23 clears the 0.75 ns transition check at every signoff corner.** The worst setup margin is +1.801 ns and worst hold is +0.143 ns. These are post-route estimates for the 65 MHz portrait layout. The [current design](../info.yaml) omits this artwork and requires a separate route. Use commit `af05833730e8fecdb517eb91329c4edd82a98581` to rebuild #23.

## Official checks

The [ttihp27a workflow](https://github.com/Unlighter/Signum/blob/af05833730e8fecdb517eb91329c4edd82a98581/.github/workflows/gds.yaml) uses LibreLane 3.1.0 and IHP SG13CMOS5L. The [resolved constraints](../evidence/65mhz-clean/resolved.sdc) use a 15.384 ns clock, 0.250 ns uncertainty, 0.750 ns maximum transition and maximum fanout 10. Tighter library limits still apply. The same constraints were in force for [layout A](65mhz-a.md), including the input and output delays and timing derates.

| Post-route report | Setup (ns) | Hold (ns) | Slew violations | Fanout violations | Capacitance violations |
|---|---:|---:|---:|---:|---:|
| [Fast · 1.32 V · −40 °C](../evidence/65mhz-clean/nom_fast_1p32V_m40C-checks.rpt) | +7.311999 | +0.199627 | 0 | 0 | 0 |
| [Typical · 1.20 V · 25 °C](../evidence/65mhz-clean/nom_typ_1p20V_25C-checks.rpt) | +6.464611 | +0.365601 | 0 | 0 | 0 |
| [Slow · 1.08 V · 125 °C](../evidence/65mhz-clean/nom_slow_1p08V_125C-checks.rpt) | +1.801420 | +0.143461 | 0 | 0 | 0 |

The fast SRAM library uses −55 °C. Route DRC, KLayout DRC, LVS, antenna, power grid, setup and hold checks each report zero violations. The [one disconnected power-pin entry](../evidence/65mhz-clean/full_disconnected_pins_table.txt) belongs to the pinless drawing. The geometry check verifies all 416 SRAM supply contacts and all 36 supply trunks.

The official jobs passed [10/10 prechecks](../evidence/65mhz-clean/precheck.xml) and [33/33 functional gate tests](../evidence/65mhz-clean/gates.xml), with zero skips. The [cases](qualification.md) cover programming, protocol responses and failure recovery. USB and Ethernet use their documented interface clocks. The 65 MHz target applies to timing closure and tests configured for a 15,384 ps period.

The [separate electrical audit](https://github.com/Unlighter/Signum/actions/runs/52856630749) passed for #23. It verifies artifact digests, compares source files and constraints with A, and checks each detailed report against the metrics. The [timing summary](../evidence/65mhz-clean/summary.rpt) lists all three corners. The same workflow rejected [#21](https://github.com/Unlighter/Signum/actions/runs/52856723668) and [#22](https://github.com/Unlighter/Signum/actions/runs/52823765745) despite their successful GDS jobs. Use the [checksums](../evidence/65mhz-clean/SHA256SUMS) to verify the local copies.

## How the layout changed

| Trial | Worst setup (ns) | Worst hold (ns) | Slew counts, fast / typical / slow | Typical core power estimate |
|---|---:|---:|---:|---:|
| [A · initial 65 MHz layout](65mhz-a.md) | +1.968 | +0.174 | 2 / 8 / 23 | 16.782 mW |
| [B · larger hold margin](https://github.com/Unlighter/Signum/actions/runs/52762798570) | +1.073 | +0.228 | 3 / 9 / 87 | 16.708 mW |
| [#21 · buffer the first 12 nets](https://github.com/Unlighter/Signum/actions/runs/52798932451) | +2.134 | +0.176 | 0 / 3 / 8 | 16.782 mW |
| [#22 · spread placement](https://github.com/Unlighter/Signum/actions/runs/52799048407) | +1.873 | +0.114 | 0 / 0 / 7 | 17.009 mW |
| [#23 · five local buffers](https://github.com/Unlighter/Signum/actions/runs/52841619754) | +1.801 | +0.143 | **0 / 0 / 0** | 17.006 mW |

The first repair cleared the original 12 nets, but two other nets failed after routing. A separate trial lowered the target placement density from 46% to 36%, changed routing capacity and repair margins, and ran another electrical repair after global-route timing optimization. That left [seven slow-corner pins on three nets](../evidence/65mhz-clean/before-slew.csv).

The [last change](https://github.com/Unlighter/Signum/compare/96f6d77...af05833) inserts five non-inverting `sg13cmos5l_buf_4` cells before detailed routing. Three isolate the drivers `_17297_/Y`, `_25906_/Y` and `_22212_/Y`. The other two isolate `_22135_/Y` and `_22634_/Y`, which had little margin in a separate timing experiment. These names and locations are specific to this synthesis and placement. Recheck them if the toolchain changes.

The [structural check](../bench/clean65.py) reverses just those five connections and removes outputless filler, decoupling and antenna cells from both exports. The rest of the Verilog must match the [routed netlist from #22](../evidence/65mhz-clean/before.v.gz) byte for byte. This checks connectivity across the repair. It assumes the buffers implement their documented identity function. It does not establish a whole-chip RTL equivalence proof.

Compared with A, #23 gives up 166 ps of setup and 31 ps of hold margin. Hold is still 98 ps better than the [60 MHz portrait](60mhz.md). Typical estimated core power rises by 1.3% from A. These numbers have yet to be measured on silicon.

## Timing cross-check

A separate [OpenROAD 26Q4 replay](../bench/sta65.py) reads the delivered netlist, extracted nominal parasitics, the same timing libraries and the resolved constraints. It reproduces all six setup and hold margins to within 0.000002 ns. It also checks that the only 95 unannotated outputs belong to clock-balancing cells with no output connection.

| Worst slew margin | Pin | Transition (ns) | Limit (ns) | Margin (ns) |
|---|---|---:|---:|---:|
| [Fast](../evidence/65mhz-clean/openroad-fast_1p32V_m40C.rpt) | `stations[3].core.store.mem/A_DIN[1]` | 0.106687 | 0.380000 | +0.273313 |
| [Typical](../evidence/65mhz-clean/openroad-typ_1p20V_25C.rpt) | `_14980_/D` | 0.459622 | 0.750000 | +0.290378 |
| [Slow](../evidence/65mhz-clean/openroad-slow_1p08V_125C.rpt) | `wire1148/A` | 0.716824 | 0.750000 | +0.033176 |

**Tool sensitivity matters.** The older [OpenSTA 2.0.17 diagnostic](../evidence/65mhz-clean/legacy-slow.rpt) flags 0 / 0 / 19 pins across the three corners, down from 1 / 10 / 55 on A. It estimates 0.81508 ns at `wire1148/A`. The 19 pins span eight nets. This discrepancy remains specific to the separate replay. The official pass refers to Tiny Tapeout’s signoff settings and toolchain.

The reduced slow-corner model uses 78,600 assigned delays derived from the SDF. Four transmitters run at 40 clocks per bit. All 802 sampled pin states match, and the [19 UIO0 edges](../evidence/65mhz-clean/edges.txt) arrive 4.475–4.543 ns after launch. This diagnostic uses worst rise and fall delays per output and routed delays per sink. It omits conditional timing checks and analog effects.

## Reproduce the results

Run these commands from the main branch with Python 3.11, gdstk 1.0.3 and NumPy. The first three checks work offline. The delay replay also needs Icarus Verilog and curl to obtain the pinned cell models.

```sh
python3 bench/clean65.py
python3 bench/test_clean65.py
python3 bench/sta65.py
python3 bench/timing.py --clean65
cmp build/bench/clean65-slow/edges.txt evidence/65mhz-clean/edges.txt
python3 tools/layout.py --clean65
python3 test/layout_check.py --clean65
```

The negative controls check four netlist mutations and fifteen individual timing and electrical failures. To regenerate the delay table, add `--sdf PATH` to the timing command using the original slow-corner SDF from the GDS logs. It checks both source and reduced hashes.

To repeat the separate static timing run, use the [Linux x86-64 OpenROAD release](https://github.com/The-OpenROAD-Project/OpenROAD/releases/tag/26Q4-5157-gb9ea992711) and run `python3 bench/sta65.py --openroad /path/to/usr/bin/openroad`. The script checks the executable and library hashes and writes fresh reports to `build/sta65/`. For the legacy comparison put OpenSTA 2.0.17 on the path and run `python3 bench/transition.py --clean65`.

To rebuild the chip, dispatch **gds** on the pinned source revision in a fork with Actions enabled. The [electrical workflow](../.github/workflows/limits.yml) checks successful 65 MHz experimental builds. With GitHub CLI access, repeat the original artifact audit while [these artifacts](../evidence/65mhz-clean/origin.json) are available.

```sh
python3 bench/accept65.py 52841619754 af05833730e8fecdb517eb91329c4edd82a98581
```

## Inspect the layout

Open `build/layout/clean65/Portrait65-Clean-Layout.html` in Chromium. Select **Portrait** for a top view of Metal2. Choose another region to restore the stack. Both the offline page and the GLB reproduce 4,464,378 rectangles across four metal and three via layers to the nearest nanometer. Vertical spacing is illustrative.

The GDS and OASIS must both match the 1,837-rectangle stencil inside the reserved window. Confirm permission to use the supplied character artwork before submitting this layout for fabrication.
