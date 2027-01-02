# Signum at 65 MHz

[Build #28](https://github.com/Unlighter/Signum/actions/runs/53157859921) · [Source `46fd527`](https://github.com/Unlighter/Signum/tree/46fd5279043b873681b698202bb6ca679c4341af) · [Official Tiny Tapeout ZIP](../evidence/signum65/tt_submission.zip) · [OASIS](../evidence/signum65/Signum.oas) · [Source and artifact hashes](../evidence/signum65/origin.json)

The 65 MHz value is a post-route timing result. Tiny Tapeout built the four-memory layout with a 15.384 ns clock period. The nominal period of a 65 MHz clock is about 15.3846 ns. This design has not been measured on silicon.

[Frozen placement by cell type](placement-65.png) · [Routing by metal layer](klayout/routing.png) · [Rebuild both placement maps](laptop.md#plot-the-frozen-layouts)

## Which design is current?

| Design | Clock | What it is used for |
|---|---:|---|
| [Signum on main](../info.yaml) | 65 MHz | Current chip with four instruction memories. It has no decorative macro, logo or lettering. |
| [Build #23](65mhz.md) | 65 MHz | Earlier route with a central artwork block. Its extra buffers and timing margins belong to that placement. |
| [v2.0.0](architecture.md#archived-50-mhz-release) | 50 MHz | Original release and bridge capture. The FPGA demonstration also uses a 50 MHz clock. |

A test can intentionally use a slower clock. For example, the instructions in the [bridge program](../examples/signum-bridge.json) count cycles for a 50 MHz source. Running that binary unchanged at 65 MHz would change its wire rates. The [four-UART example](../examples/signum-uart65.json) instead uses 40 clocks per bit at 65 MHz, for 1.625 Mbaud on each output.

## Physical results

The [official workflow](../.github/workflows/gds.yaml) runs the `ttihp27a` build, precheck and gate-level test actions. All [10 prechecks](../evidence/signum65/precheck.xml) and all [33 gate tests](../evidence/signum65/gates.xml) passed. The gate tests verify digital behavior. The following timing calculation uses extracted wire delays and cell models for three combinations of process, voltage and temperature.

| Corner | Setup ns | Hold ns | Slew | Fanout | Capacitance |
|---|---:|---:|---:|---:|---:|
| fast_1p32V_m40C | +7.520081 | +0.128409 | 0 | 0 | 0 |
| typ_1p20V_25C | +6.284998 | +0.322866 | 0 | 0 | 0 |
| slow_1p08V_125C | +1.299082 | +0.166038 | 0 | 0 | 0 |

Setup is the time left for data to arrive before the next clock edge. Hold is the time by which data stays stable beyond the required interval after an edge. The smallest margins are **+1.299 ns for setup** and **+0.128 ns for hold**. All three corners meet the 0.75 ns transition constraint, fanout and capacitance limits.

Slew measures how quickly a signal changes. A circuit can have positive timing margins and still have a signal that changes too slowly. The [constraints](../evidence/signum65/resolved.sdc) set a global 0.75 ns transition limit, fanout of 10 and 0.25 ns clock uncertainty. Tighter library limits still apply. The last three columns count violations in each model. The same pin can appear in more than one corner, so compare the worst case instead of adding the three rows.

[Summary](../evidence/signum65/summary.rpt) · [Fast](../evidence/signum65/nom_fast_1p32V_m40C-checks.rpt) · [Typical](../evidence/signum65/nom_typ_1p20V_25C-checks.rpt) · [Slow](../evidence/signum65/nom_slow_1p08V_125C-checks.rpt)

## Power at 65 MHz

The [Tiny Tapeout archive](../evidence/signum65/tt_submission.zip) gives an estimated total of **17.16 mW**. Internal cell activity accounts for 14.49 mW, switching for 2.63 mW and leakage for 0.04 mW. These are model estimates. Workload and operating conditions affect the result.

To inspect the numbers, run the following from the repository root. The metrics file stores power in watts.

```sh
python3 - <<'PYTHON'
import csv
from zipfile import ZipFile

with ZipFile("evidence/signum65/tt_submission.zip") as archive:
    data = archive.read("tt_submission/stats/metrics.csv").decode()
for name, value in csv.reader(data.splitlines()):
    if name.startswith("power__") and name.endswith("__total"):
        print(name, round(1000 * float(value), 2), "mW")
PYTHON
```

The [50 MHz activity experiment](experiments.md#power-and-activity) measures a different quantity. It counts transitions on selected wires during a UART workload.

## What changed in the final route?

[Build #26](https://github.com/Unlighter/Signum/actions/runs/53134068590) met setup and hold with the artwork removed. However, the slow model flagged [seven pins on three nets](../evidence/signum65/before-slew.csv). Two of those pins also exceeded the typical-corner limit. The worst slow-corner transition was 1.656 ns against a 0.750 ns limit.

[Build #27](https://github.com/Unlighter/Signum/actions/runs/53148490619) added three non-inverting buffers. It cleared the original failures. Rerouting exposed [two pins on one other wire](../evidence/signum65/intermediate-slew.csv) at 0.756951 ns in the slow model. The fourth buffer in build #28 isolates that wire from its driver. The clock period, transition limit and timing corners stayed the same.

To check the logic, the verifier reconnects the original four drivers in memory, removes the four buffers and compares the remaining logic with the [pre-repair netlist](../evidence/signum65/before.v.gz). It ignores only the explicitly recognized filler, decoupling and antenna cells. This checks connectivity. The new electrical report above checks the effect on signal edges.

## Verify the files

Use Python 3.11 in the repository root. The [checker](../bench/plain65.py) compares the current hardware source with the archived build inputs. Version 2.1.0 removes introductory comments from the original source files. The checker removes those banners from the verified ZIP in memory and compares every remaining byte with the working tree. It also reconstructs the 11 original test and workflow inputs and checks their recorded hashes. The placement configuration, timing constraints, SRAM macros and layout files are unchanged. It checks the identities of the routed files, all test names and results, three timing reports, 416 SRAM power contacts and 36 full-height supply trunks. The strict mode exits with an error on any timing or electrical violation.

```sh
python3 -m pip install gdstk==1.0.3 numpy
python3 bench/plain65.py --strict
python3 tools/layout.py --plain65
python3 test/layout_check.py --plain65
```

The last two commands export the routed metal and via shapes to HTML and GLB and compare the reconstructed positions against the GDS to the nearest nanometre. Open `build/layout/signum65/Signum65-Layout.html` in Chromium. To inspect the cells or change the display palette, use the [KLayout instructions](laptop.md#open-the-chip-in-klayout).

To repeat hardening, run **Actions → gds → Run workflow** on a branch at commit `46fd5279043b873681b698202bb6ca679c4341af` in a fork. Keep the resulting timing reports, precheck and gate output together. A rerun may use a newer tool image. Check the [run metadata](../evidence/signum65/origin.json) before comparing different routes.
