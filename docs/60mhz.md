# Signum at 60 MHz

[Open the full 3D die](https://unlighter.github.io/Signum/portrait.html) · [Run four UART senders](https://unlighter.github.io/Signum/studio.html#20) · [Exact build source](https://github.com/Unlighter/Signum/tree/d96cf0b1659e17c1d779c9438d73bd93a662e326) · [Tiny Tapeout build](https://github.com/Unlighter/Signum/actions/runs/52692654229)

The artwork build uses the same four-station instruction set and the same four 256 × 32 SRAMs as v2.0.0. The original 50 MHz submission remains at the repository root so the [public draw](trial.md) and its released hardware can be verified. The 60 MHz builds are separate physical implementations. The branch names below identify experiments. Use the linked commit IDs for reproducibility.

Both 60 MHz runs passed GDS, 10/10 prechecks and 13/13 gate tests. The archived portrait [precheck XML](../evidence/60mhz/precheck.xml) and [gate XML](../evidence/60mhz/gates.xml) preserve the test names and individual results. The same 13 pin cases passed locally using both inferred RAM and IHP SRAM models.

## What changed

The original slow corner had 2.941 ns to spare at 20 ns. Shortening the period to 16.666 ns costs 3.334 ns, so the old layout could not justify 60 MHz. Both new runs use a 4.5 ns setup target for the timing repair passes at placement and global routing. The portrait also moves the placement density target from 44% to 46%. This is a comparison of two complete floorplans. Differences cannot be assigned to the illustration alone.

| Build | Period | Worst setup | Worst hold | Typical core estimate |
|---|---:|---:|---:|---:|
| [Original release](https://github.com/Unlighter/Signum/actions/runs/52585947932) | 20 ns | +2.941 ns | +0.226 ns | 12.554 mW |
| [Plain 60 MHz](https://github.com/Unlighter/Signum/actions/runs/52690736257) | 16.666 ns | +1.899 ns | +0.232 ns | 15.070 mW |
| [Portrait 60 MHz](https://github.com/Unlighter/Signum/actions/runs/52692654229) | 16.666 ns | +2.182 ns | +0.045 ns | 15.377 mW |

Both 60 MHz builds use the official Tiny Tapeout ttihp27a action. The plain build at [c675388](https://github.com/Unlighter/Signum/tree/c675388d0446d8b30ff1b571f1ad1243453db7d7) has the more comfortable hold margin. The [portrait build](../evidence/60mhz) improves setup at the cost of a smaller positive hold margin. These are extracted static timing and estimated activity figures. Board and silicon performance remain unmeasured.

| Portrait corner | Setup | Hold |
|---|---:|---:|
| [Fast, 1.32 V, −40 °C](../evidence/60mhz/nom_fast_1p32V_m40C-checks.rpt) | +8.5331 ns | +0.0454 ns |
| [Typical, 1.20 V, 25 °C](../evidence/60mhz/nom_typ_1p20V_25C-checks.rpt) | +7.4664 ns | +0.2399 ns |
| [Slow, 1.08 V, 125 °C](../evidence/60mhz/nom_slow_1p08V_125C-checks.rpt) | +2.1815 ns | +0.5877 ns |

The fast SRAM model uses −55 °C. Both layouts report zero setup, hold, slew, capacitance, fanout, route, KLayout DRC, LVS and antenna violations. One [noncritical missing power-pin report](../evidence/60mhz/full_disconnected_pins_table.txt) points to the intentionally pinless portrait. The geometric supply audit covers 416 SRAM pins and 36 full-height Metal4 supply trunks.

## Inspect the artwork

The illustrated floorplan reserves a 177.60 × 264.60 µm region centered on (862.08, 355.32) µm. The pinless block contains 1,837 rectangles on Metal2. It leaves the upper two routing layers open. Its [drawing source and generator](https://github.com/Unlighter/Signum/tree/d96cf0b1659e17c1d779c9438d73bd93a662e326/art) are specific to that branch. The illustration is a generated monochrome interpretation of a supplied reference. The underlying character is third-party material. Confirm reproduction rights before using this version for fabrication or a competition submission.

The [checker](../tools/portrait.py) clips the final Metal2 geometry in the macro footprint and takes the symmetric difference against the placed mask. Both GDS and OASIS contain 18,462.4704 µm² of artwork and zero difference at 1 nm precision. The browser and GLB exports reconstruct 4,391,421 drawing rectangles across seven layers. Vertical spacing and the overview’s density colors aid inspection.

Open the [full die](https://unlighter.github.io/Signum/portrait.html) for an initial top view of the center with only Metal2 visible. Switch to **SRAM edge** to restore all layers, or use the individual controls. For [Tiny Tapeout’s 3D viewer](https://gds-viewer.tinytapeout.com/?model=https://unlighter.github.io/Signum/portrait.oas&pdk=ihp-sg13cmos5l), load the [OASIS file](../evidence/60mhz/Weave2.oas) and isolate Metal2.

## Reproduce the checks

Use the [test dependencies](verification.md) and gdstk 1.0.3. Run from the root of main.

```sh
python3 tools/portrait.py
python3 bench/timing.py --portrait
python3 tools/layout.py --portrait
python3 test/layout_check.py --portrait
```

The [official submission ZIP](../evidence/60mhz/tt_submission.zip) is unmodified. It includes the routed netlist, SPEF, both layout streams, statistics, design inputs and the build identity. To rerun the physical action from the [source commit](https://github.com/Unlighter/Signum/commit/d96cf0b1659e17c1d779c9438d73bd93a662e326), select the gds workflow on experiment/portrait. Only the physical inputs are authoritative within that source snapshot. Its older README and released-chip experiments describe the 50 MHz baseline. See this page for the new results.

Host and station tests use a 16.666 ns test clock. Interface-specific tests keep their required clocks, including Ethernet at 50 MHz and USB at 24 or 48 MHz. Do not speed up a wire format by changing the system clock without retiming its program.

The [reduced delay replay](experiments.md#delayed-gate-replay) derives 75,566 propagation delays from the slow-corner SDF, including 50,290 interconnect sinks. Four transmitters run at 1.5 Mbaud. All 802 sampled outputs, directions and markers match the expected two 0x55 characters per sender. UIO0 changes 19 times at offsets between 4.192 and 4.248 ns from the rising clock edge. The studio example checks the same sampled logic without timing delays. Rebuild the compressed table with `python3 bench/timing.py --portrait --sdf PATH` using the final nominal slow SDF from this run's GDS_logs artifact.
