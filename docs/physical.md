# CMOS5L release

[Layout and reports](../evidence/Rivet-CMOS5L.zip) · [Receipt](../evidence/receipt.json) · [Build](https://github.com/Unlighter/ASIC-/actions/runs/51913623466) · [Packaging](https://github.com/Unlighter/ASIC-/actions/runs/51930871065)

The selected [design revision](https://github.com/Unlighter/ASIC-/tree/841961513c7102184700885d3f199174330dc922)
targets 8×4 Tiny Tapeout tiles on IHP SG13CMOS5L at 40 MHz.
The design files match the release checkout byte for byte. All ten
prechecks passed, including KLayout SG13CMOS5L DRC, pin and boundary
checks. The original gate job and a separate
[replay of the same netlist](https://github.com/Unlighter/ASIC-/actions/runs/51923943142)
each passed eight tests, including low-speed USB enumeration, an
unacknowledged interrupt report, a bad Ethernet FCS and a checked
Manchester reply. The USB test uses a 24 MHz system clock. The
other seven tests use 40 MHz.

![Distribution of logic, buffers, delay cells and flip-flops in the selected GDS](placement.svg)

The GDS boundary is 1,724.16 × 710.64 µm. The flow reports 33,842
standard cells, 565,481 µm² standard-cell area and 46.80% utilization.
The plot shows one mark per selected cell at the center of its transformed
bounds. It omits ties, fillers, decoupling capacitors, antenna cells,
routing and vias. Regenerate with `python3 tools/placement.py` after
installing gdstk. The dots do not indicate exact cell footprints.

## Routed results at 40 MHz

| Nominal interconnect corner | Worst setup | Worst hold |
|---|---:|---:|
| Slow, 1.08 V, 125 °C | +10.370 ns | +0.598 ns |
| Typical, 1.20 V, 25 °C | +12.096 ns | +0.282 ns |
| Fast, 1.32 V, −40 °C | +13.043 ns | +0.105 ns |

The final metrics report zero Magic DRC, LVS, antenna, max slew,
max capacitance and max fanout violations. During development, a
functional gate test exposed unknown startup values in the USB
engine. The [fix](https://github.com/Unlighter/ASIC-/commit/841961513c7102184700885d3f199174330dc922)
initializes its state and holds each Manchester half-bit across the
correct transmit clocks. The release uses the rebuilt layout.

The results use the template's generic clock and I/O constraints.
OpenROAD warned about incomplete estimates during global-route repair,
unsupported LEF enclosure rules and no long-wire threshold. The flow
also uses assumed voltage sources for the power grid. The separate
KLayout precheck matters because the routing engine does not apply every
foundry rule. These reports do not establish package delay, external
SPI limits, metastability rates, measured power or silicon frequency.

## Delay simulation

The [three-corner replay](https://github.com/Unlighter/ASIC-/actions/runs/51923943135)
passed eight tests at each corner. The adapter included 63,376 delayed
cell inputs, 24 output nets and 59,097 cell arcs per run. The [saved
results](../evidence/replay.json) record the netlist and SPEF hashes,
test names, job links and simulated MISO delays. Compare the
[CI excerpts](../evidence/logs/) with the original job logs.
The MISO monitor counts transitions while selected and out of reset.

| Process library | Tests passed | Transitions | Simulated clock-to-MISO range |
|---|---:|---:|---:|
| Slow | 8/8 | 3,180 | 2.530–2.601 ns |
| Typical | 8/8 | 3,180 | 1.614–1.673 ns |
| Fast | 8/8 | 3,180 | 1.104–1.132 ns |

To regenerate the experiment, install the test requirements, Icarus
Verilog and OpenSTA 2.0.17 as in [the workflow](../.github/workflows/delays.yml).
Run `python3 timing/run.py slow`, then repeat with `typ` and `fast`.
The script uses the archived Verilog and nominal SPEF, and fetches
standard cell models and Liberty from the archived IHP PDK revision.
OpenSTA writes SDF. The [adapter](../timing/prepare.py) models each
interconnect sink with an individual wire delay, including output
ports. It reduces conditional cell paths to the longest rise and
fall for each input/output pair, then uses Icarus SDF annotation
on unconditional paths at picosecond resolution. The monitor
requires observable nonzero delay on the host MISO path.

This is an additional digital experiment. Timing checks such as
setup, hold and recovery are absent from the simulator models.
Combining worst conditional arcs can change reconvergent behavior.
Use the Tiny Tapeout timing reports for closure. The replay does
not cover analog pads or all process and interconnect combinations.

## Verify and rebuild

Run `python3 tools/verify_archive.py` with a trusted checkout. The
offline verifier checks the entire ZIP digest, exact source set,
deliverable hashes, selected run identity, XML test names and results,
metrics, electrical counts and setup and hold slack at all three corners.
The ZIP includes GDS, OASIS, LEF, Verilog, nominal SPEF, resolved
configuration, PDK metadata, final metrics, violator lists and the
original gate and precheck results. The eight-test replay and timed
runs are recorded separately in the checkout.
A digest verifies identity within a trusted checkout.
It does not independently reproduce any tool result.

To build a new layout, use the [CMOS5L workflow](../.github/workflows/gds.yaml).
The selected Tiny Tapeout action revision was
`cb8b42247b1281559588339aa31dc0229e10a273`. A moving action branch
can change. Keep the original run and digest in
[selected.json](../evidence/selected.json) until a replacement has passed.
