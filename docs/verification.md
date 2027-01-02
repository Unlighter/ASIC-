# Verifying Signum

Run [the test suite](../README.md#test-the-current-design) from the root of `main` to exercise the current artwork-free [65 MHz design](../info.yaml). The [archived 65 MHz report](65mhz.md) covers build #23. Use `python3 bench/clean65.py` to check that earlier result. The [history page](history.md) records the original 50 MHz release and other implementations.

For tests added after v2.0.0, follow the [experiment guide](experiments.md). It covers protocol selection, decoder limits, margin measurements, processor lockstep and power estimates.

## Reproduce the tests

Use Python 3.11, Make, Verilator, Icarus Verilog, sigrok-cli, Chromium, Yosys 0.52 and Lean 4.19.0. The [test workflow](../.github/workflows/test.yml) runs the simulations and firmware checks. The [Lean workflow](../.github/workflows/lean.yml) runs the full `make proof` target, including the Yosys SAT checks. The [FPGA workflow](../.github/workflows/fpga.yml) synthesizes and routes the design for an ECP5-25K at 50 MHz with Yosys and nextpnr. Its badge reports the route result on `main`. It does not measure board speed or the 65 MHz ASIC timing.

~~~sh
python3 -m pip install -r test/requirements.txt gdstk==1.0.3 numpy playwright==1.55.0
make test
make ihp
make proof
make replay
make adapter
make routes mutations
make archive
python3 signum/v2/gates.py
python3 tools/map/check.py
~~~

| Test | What to inspect |
|---|---|
| `make test` | Assembler rejection tests, Verilator lint and 33 chip-level tests with inferred SRAM |
| `make ihp` | The same pin tests using the two IHP memory models shipped under [test/](../test) |
| `make proof` | Lean certificates for the processor, boot and pin safety, plus four SAT harnesses and their negative controls |
| `make replay` | Rebuild the browser simulator with Yosys and compare each built-in demo to Icarus. Decode the pin traces with sigrok |
| `make adapter` | Exercise all four SPI modes with live UART, SPI and I²C peers. Compare the recorded inputs and simulated outputs in the studio |
| `make routes` | Compile and test 31 byte filters on the same UART transport, then generate fresh pattern matching challenges |
| `make mutations` | Rerun the [flash and receiver campaign](../evidence/mutations.json) and check the first externally visible differences |
| `python3 bench/qualify.py 60` | [33 pin tests](qualification.md) on the routed portrait chip. Use 50 for the original netlist |
| `python3 bench/transition.py` | Recheck the original portrait layout with a 750 ps transition limit. Add `--65mhz` for layout A or `--clean65` for build #23 |
| `python3 bench/clean65.py` | [Build #23](65mhz.md) with strict checks for each corner and a wiring comparison with #22 |
| `python3 bench/test_clean65.py` | Reject four wiring mutations and fifteen individual electrical and timing failures |
| `python3 bench/sta65.py` | Verify the three OpenROAD replays. Pass `--openroad PATH` to regenerate them |
| `python3 bench/clock65.py` | [Archived 65 MHz layout A](65mhz-a.md) with its original electrical failures. Add `--require-clean-slew` to reject any residual violations |
| `python3 bench/slew.py` | Trace each flagged pin through the extracted SPEF to its driver |
| `python3 bench/timing.py --65mhz` | Replay layout A with reduced slow-corner delays. Use `--clean65` instead for build #23 |
| `make archive` | Verify the archive digest, chip identity, input files, reports, test inventories and SRAM supply connections |
| `gates.py` | Simulate the delivered netlist with functional models and match all nine programs against [RTL samples](../evidence/captures.json) |
| `tools/map/check.py` | Check all five offline diagrams and compare 27,040 bridge samples and 802 samples from the 65 MHz UART demo |

The [pin tests](../signum/peers.py) load the programs through the public interface. The [I²C target](../signum/bus.py) stretches the clock and rejects transfers. The [link tests](../signum/v2/links.py) include both USB speeds, flash fallback, Ethernet and the programmable receiver. The serial bridge is an additional replay. The 27,040-sample trace is included in the 170,040 samples across all four SPI modes.

## Proof boundaries

[Lean 4](https://lean-lang.org/) is the theorem prover also used to check mathematical proofs. Here the statements describe how digital circuits behave. For example, the [UART proof](../formal/Aperture.lean) checks when the receiver samples each bit under an assumed timing model. The [pin sweep](experiments.md#how-far-can-the-uart-drift) tests that prediction in simulation.

The [Lean 4 badge](https://github.com/Unlighter/Signum/actions/workflows/lean.yml?query=branch%3Amain) tracks the entire proof job. Open a successful run and download `signum-proof` to inspect the generated Lean files and solver logs. The checks treat Lean warnings as errors. Some proofs use Lean’s compiled evaluation, which adds `Lean.ofReduceBool` to their reported assumptions.

The [processor extractor](../formal/processor.py) turns the synthesized register inputs and outputs into Lean functions. The [processor specification](../formal/Engine.lean) defines an independent step and carries the result across finite traces. It checks 199 state bits and 139 output bits for arbitrary input words. The [open-drain proof](../formal/Drain.lean) also depends on the assembled I²C reader. Four invalid images must fail the certificate check.

The [boot proof](../formal/Boot.lean) checks launch conditions against the loader logic extracted from [flash.v](../src/flash.v). It also compares the receiver’s two-bit CRC update with serial folding. The [SAT tests](../signum/v2/check.py) check the engine, station, receiver and ring. The memory reads are unconstrained. The suite requires a counterexample for each of 32 targeted edits, independently of the 110 peripheral mutations.

These arguments cover specific digital properties. They assume the documented reset, clock and interface conditions. They leave SRAM circuitry, external devices, physical timing and whole-chip behavior outside the proof.

## Physical checks

[Build #28](signum65.md) covers the current 65 MHz layout. Check its source, precheck, gate results and physical limits with `python3 bench/plain65.py --strict`. [Build #23 and its timing replay](65mhz.md#timing-cross-check) cover the archived layout with artwork. The following packaging instructions apply to the archived 50 MHz release.

The [GDS workflow](../.github/workflows/gds.yaml) uses the official Tiny Tapeout `ttihp27a` action and runs its precheck and gate jobs on the same build. The [archive](../evidence/Signum-CMOS5L.zip) includes the routed layout and reports. The [receipt](../evidence/receipt.json) identifies the build commit, workflow and hashes. For the measured setup and hold margins, see [physical evidence](architecture.md#physical-evidence).

Tiny Tapeout built [commit `595a305`](https://github.com/Unlighter/Signum/commit/595a3053318c2f54e69198871d07fc1ecd84cbb5) in [run 52585947932](https://github.com/Unlighter/Signum/actions/runs/52585947932). The release adds the resulting files and reorganizes the supporting tools and documentation. The original receipt covers 39 build and gate-test inputs. For this release, [the comparison code](../tools/frozen.py) maps renamed files to their recorded paths and reverses a fixed list of name, header, import, command spelling and documentation changes. The physical recipes differ. The checker verifies the current configuration against its own hash and reads the 50 MHz recipe from the original ZIP. It checks the recovered files against the receipt. The archived files are unchanged. The [build #28 audit](signum65.md#verify-the-files) separately accounts for the removed file banners. The [packager](../signum/v2/release.py) compares those files against Git when preparing the archive. The offline check uses their recorded SHA-256 digests and checks the standalone [3D layout](../evidence/Signum.oas) against the archived OASIS bytes.

To reproduce the evidence bundle from the original run, download the four artifacts as ZIPs. Run this in a Git checkout that includes the build commit. The command replaces the local bundle, viewer file and receipt.

~~~sh
python3 signum/v2/release.py --pack tt_submission.zip precheck_reports.zip gatelevel_test_results.zip GDS_logs.zip
~~~

The local simulation wrapper substitutes [test/bank.v](../test/bank.v) for the physical macro and its port buffers. The hardware build uses [src/primitives.v](../src/primitives.v) and the foundry macro. Gate replay uses functional cells without propagation delays. Static timing analysis covers the three reported corners. Neither a board nor a fabricated chip has been measured.

### Preparing a GitHub release

Run `make release65` with Python 3.11, gdstk 1.0.3, NumPy, Pillow and DejaVu Sans installed. It checks the build #28 inputs and reports, reconstructs the 3D geometry, checks the two placement maps and packages the 65 MHz files in `build/release65`. Run `sha256sum -c SHA256SUMS` from that directory to verify the seven downloads. GitHub generates the source archives separately.

To attach the files on GitHub, create a draft targeting the full commit ID at the tip of `main`. Run [Attach verified release files](../.github/workflows/release.yml) on that revision with the draft tag. The workflow leaves publication to the maintainer. The 50 MHz files are preserved under [v2.0.0](https://github.com/Unlighter/Signum/releases/tag/v2.0.0). Only the [GDS workflow](../.github/workflows/gds.yaml) builds the physical chip.

## Development and attribution

This is an AI-assisted design. OpenAI Codex developed the architecture, RTL, firmware, assembler, verification code, proofs, interactive bench and documentation from the project brief. Public designs were reviewed for architectural tradeoffs. No competing project's source, layout or measured results are included. Independent human review and hardware validation remain important before fabrication.

The CMOS5L configuration, test harness and workflow adapt the [Apache-2.0 Tiny Tapeout Verilog template](https://github.com/TinyTapeout/ttihp-verilog-template/tree/231f26a58b8d2efbab25bef24b29c94362a431a3). Changes include the source list, 8 × 4 floorplan, SRAM placement and supplies, clock constraints and gate test hookup. The SRAM simulation models and synthesis declarations retain their [IHP Open PDK](https://github.com/IHP-GmbH/IHP-Open-PDK/tree/e73adb4045731ddec21634146d536380057f6a26/ihp-sg13g2/libs.ref/sg13g2_sram/verilog) license notices.
