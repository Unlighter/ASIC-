# CMOS5L release

The [selected Tiny Tapeout run](https://github.com/Unlighter/ASIC-/actions/runs/51756855843)
built `33f7c35a4115762568e0a4a6700996bba63e437b` on the CMOS5L
flow. All nine prechecks passed, including the KLayout SG13CMOS5L DRC,
pin and boundary checks. All three gate-level tests passed. An
[independent replay](https://github.com/Unlighter/ASIC-/actions/runs/51765974090)
repeated those tests using the downloaded netlist.

[Download the physical archive](../evidence/Rivet-CMOS5L.zip) ·
[Read the machine-readable receipt](../evidence/receipt.json) ·
[Review packaging and hashes](https://github.com/Unlighter/ASIC-/actions/runs/51772134664)

The archive contains GDS, OASIS, LEF, the powered gate netlist, nominal
SPEF, resolved flow configuration and PDK metadata, final metrics,
per-corner reports, precheck and simulation results. The versioned
archive survives expiration of the original workflow artifacts.
From a trusted checkout run the following command with Python 3.11.

```sh
python3 tools/verify_archive.py
```

This compares the design files to the receipt, checks the archive and
its deliverables, and checks timing and physical counts against the
recorded metrics. It does not execute the foundry tools again.

## Routed results at 25 MHz

6×4 tiles, 1,289.28 × 710.64 µm die boundary. The flow reports 17,240
standard cells, 320,107 µm² standard-cell area and 35.47% utilization.
Magic DRC, LVS, antenna, max slew, max capacitance and max fanout counts
are all zero. The separate Tiny Tapeout precheck ran KLayout DRC.

| Nominal interconnect corner | Worst setup | Worst hold |
|---|---:|---:|
| Slow, 1.08 V, 125 °C | +21.480 ns | +0.599 ns |
| Typical, 1.20 V, 25 °C | +22.314 ns | +0.282 ns |
| Fast, 1.32 V, −40 °C | +22.815 ns | +0.106 ns |

The numbers are extracted timing under the template's generic clock
and I/O constraints. They do not establish an external SPI rating,
package delay, metastability rate, silicon frequency or measured power.
Use the 25 MHz design point. The gate tests are functional simulations
without SDF. Power-grid results use the flow's assumed sources.

## Why this revision

The [first checked layout](https://github.com/Unlighter/ASIC-/actions/runs/51744364361)
passed precheck and timing at 25 MHz, yet its final metrics reported
45 slow-corner slew violations and 167 fanout violations. The reroute
kept the RTL and clock period identical. It limited sink clusters to five,
used 75 µm cluster diameter and 150 µm clock-buffer spacing, tightened
wire and transition repair margins, and enabled post-global-route
design and timing repair. Leaf buffers increased from 165 to 527.
Utilization rose from 33.77% to 35.47%. Worst hold improved from 99 ps
to 106 ps. No timing corner was removed.

## Rebuild

Use [gds.yaml](../.github/workflows/gds.yaml) with GitHub Actions or
the equivalent Tiny Tapeout local flow. The selected action revision was
`3412659307918422f3f0727917cf9b499aaca588`. Rebuilds against a moving
action branch can differ. The selected run ID and GDS digest are pinned
in [selected.json](../evidence/selected.json). Use the receipt workflow
with a successful run ID to validate later builds against their inputs.
A new release needs its own receipt and archive.
