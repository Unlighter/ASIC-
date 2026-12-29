# CMOS5L release

[Layout and reports](../evidence/Rivet-CMOS5L.zip) · [Receipt](../evidence/receipt.json) · [Build](https://github.com/Unlighter/ASIC-/actions/runs/51951201238) · [Packaging](https://github.com/Unlighter/ASIC-/actions/runs/51989803630)

The selected [design revision](https://github.com/Unlighter/ASIC-/tree/5fea1368e17bd10666cbdda085508130fcaf44e5)
targets 8×4 Tiny Tapeout tiles on IHP SG13CMOS5L at 40 MHz.
The design files match the release checkout byte for byte. All ten
prechecks passed, including KLayout SG13CMOS5L DRC, pin and boundary
checks. The original gate job and a separate
[replay of the same netlist](https://github.com/Unlighter/ASIC-/actions/runs/51986784208)
each passed nine tests, including low-speed USB enumeration, an
unacknowledged interrupt report, a bad Ethernet FCS and a checked
Manchester reply and autonomous forwarding from UART to SPI. The USB test uses a 24 MHz system clock. The
other eight tests use 40 MHz.

![Distribution of logic, buffers, delay cells and flip-flops in the selected GDS](placement.svg)

The GDS boundary is 1,724.16 × 710.64 µm. The flow reports 35,434
standard cells, 587,537 µm² standard-cell area and 48.63% utilization.
The plot shows one mark per selected cell at the center of its transformed
bounds. It omits ties, fillers, decoupling capacitors, antenna cells,
routing and vias. Regenerate with `python3 tools/placement.py` after
installing gdstk. The dots do not indicate exact cell footprints.

## Routed results at 40 MHz

| Nominal interconnect corner | Worst setup | Worst hold |
|---|---:|---:|
| Slow, 1.08 V, 125 °C | +10.577 ns | +0.609 ns |
| Typical, 1.20 V, 25 °C | +12.119 ns | +0.288 ns |
| Fast, 1.32 V, −40 °C | +13.046 ns | +0.110 ns |

The final metrics report zero Magic DRC, LVS, antenna, max slew,
max capacitance and max fanout violations. During development, a
functional gate test exposed unknown startup values in the USB
engine. The [fix](https://github.com/Unlighter/ASIC-/commit/841961513c7102184700885d3f199174330dc922)
initializes its state and holds each Manchester half-bit across the
correct transmit clocks. The selected layout also includes Relay.

The results use the template's generic clock and I/O constraints.
OpenROAD warned about incomplete estimates during global-route repair,
unsupported LEF enclosure rules and no long-wire threshold. The flow
also uses assumed voltage sources for the power grid. The separate
KLayout precheck matters because the routing engine does not apply every
foundry rule. These reports do not establish package delay, external
SPI limits, metastability rates, measured power or silicon frequency.

## Delay simulation

The [three-corner replay](https://github.com/Unlighter/ASIC-/actions/runs/51986784275)
passed nine tests at each corner. The adapter included 66,929 delayed
cell inputs, 24 output nets and 62,513 cell arcs per run. The [saved
results](../evidence/replay.json) record the netlist and SPEF hashes,
test names, job links and simulated MISO delays. Compare the
[CI excerpts](../evidence/logs/) with the original job logs.
The MISO monitor counts transitions while selected and out of reset.

| Process library | Tests passed | Transitions | Simulated clock-to-MISO range |
|---|---:|---:|---:|
| Slow | 9/9 | 3,762 | 2.696–2.792 ns |
| Typical | 9/9 | 3,762 | 1.712–1.788 ns |
| Fast | 9/9 | 3,762 | 1.163–1.202 ns |

Separate [burst replays](links.md#two-clock-aligned-exchanges) exercise
externally gated traffic at 36 and 50 MHz. Use `BURSTS=1 python3 timing/run.py slow`
to select these two cases. The archived Tiny Tapeout closure results above
are at 40 MHz.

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
original gate and precheck results. The nine-test replay and timed
runs are recorded separately in the checkout.
A digest verifies identity within a trusted checkout.
It does not independently reproduce any tool result.

To build a new layout, use the [CMOS5L workflow](../.github/workflows/gds.yaml).
The selected Tiny Tapeout action revision was
`cb8b42247b1281559588339aa31dc0229e10a273`. A moving action branch
can change. Keep the original run and digest in
[selected.json](../evidence/selected.json) until a replacement has passed.

## Which build?

| Revision | What changed | Evidence |
|---|---|---|
| [Link](https://github.com/Unlighter/ASIC-/tree/aa547164bac9b8a97b56fbb97d9008164f2323b8) | Two lanes and a shared recorder, USB and Manchester port | 40 MHz layout, eight gate tests |
| [Relay](https://github.com/Unlighter/ASIC-/tree/a86d66e31dee9a768b1681c43eee8747d68a8d22) | A third processor can borrow the recorder store to connect the lanes | Release layout above, nine gate tests, three timed replays |
| [Reach](reach.md) | One 1,024-word store in four banks plus two lane engines, full-speed HID and Ethernet policy execution | Separate RTL, SRAM-model, proof, FPGA and CMOS5L workflows |
| [Weave](weave.md) | Four processors with private 256×32 SRAMs, exception handling and ring transfers | Separate [50 MHz CMOS5L build](https://github.com/Unlighter/ASIC-/actions/runs/52228688615) and [engine proofs](https://github.com/Unlighter/ASIC-/actions/runs/52228688631) |
| [Weave 2](weave2.md) | Four processors, integrated flash startup, programmable two-bit receiver and a timed serial bridge | Separate [50 MHz CMOS5L build](https://github.com/Unlighter/ASIC-/actions/runs/52519401025) and [release evidence](../weave/v2/receipt.json) |

The default Tiny Tapeout entry point uses Relay. Reach, Weave and Weave 2 each have
their own generated source tree, top name and clock target. Use the matching
documentation when interpreting measurements.

## Interconnect viewer

[Open the offline viewer](../lab/Die.html) after downloading the file.
It contains three windows into the archived Relay layout. The extractor
checks the layout hash, clips Metal1…4 and Via1…3 drawing shapes and
partitions them into rectangles. Counts describe rectangle fragments,
not distinct nets. Height and thickness are illustrative. The viewer
contains neither transistor models nor extracted resistance and capacitance.

Run `make die` with gdstk 1.0.3 to regenerate all three windows and check
byte equality. Pan with Shift and drag, or switch to plan view for exact
in-plane proportions.

![Interconnect viewer](interconnect.jpg)
