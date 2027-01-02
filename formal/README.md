# What the proofs establish

Run `make proof` from the repository root with [the verification tools](../docs/verification.md#reproduce-the-tests). The build uses Lean 4.19.0 and Yosys to compare the design with independently written specifications.

| Question | Where to look |
|---|---|
| Does one processor step match the specification? | [Engine.lean](Engine.lean) and the [RTL extractor](processor.py) cover 199 state bits and 139 output bits. |
| When can the loader start a program? | [Boot.lean](Boot.lean) checks launch conditions against the extracted loader. |
| Can this compiled program drive a line high? | [Drain.lean](Drain.lean) checks the pin safety condition. The build also checks that four unsafe instructions fail certification. |
| Which bit periods keep the UART samples inside their windows? | [Aperture.lean](Aperture.lean) checks the assumed sampling schedule. The [pin sweep](../docs/experiments.md#how-far-can-the-uart-drift) tests the actual receiver. |

## Reading a run

The [Lean 4 workflow](https://github.com/Unlighter/Signum/actions/workflows/lean.yml?query=branch%3Amain) runs the same command on GitHub. In its `signum-proof` archive, open `Signum.lean` for the extracted processor and [ALU specification](ALU.lean), `Boot.lean` for startup and CRC updates, and `Drain.lean` for the generated I²C program. The UART proof runs directly from `formal/Aperture.lean`.

Look for four `baseline proved` lines in the log. Yosys should find a counterexample for each of 32 deliberate faults. The final four `Rejected` lines show that Lean also caught every unsafe test program.

See the [proof boundaries](../docs/verification.md#proof-boundaries) for assumptions about reset, memory and the surrounding hardware. Physical timing comes from the [routed layout](../docs/signum65.md).
