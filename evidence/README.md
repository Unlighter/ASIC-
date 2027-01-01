# Which report goes with which chip?

Start with [signum65](signum65) for the current 65 MHz design. Its [source record](signum65/origin.json), [gate tests](signum65/gates.xml), [prechecks](signum65/precheck.xml) and [layout](signum65/Signum.oas) all come from build #28. The [verification commands](../docs/signum65.md#verify-the-files) check them together.

| Earlier build | Reason to open it |
|---|---|
| [65 MHz, build #23](65mhz-clean) | Inspect the previous layout with a central artwork block and its [five timing repairs](../docs/65mhz.md#how-the-layout-changed). |
| [65 MHz, trial A](65mhz) | Trace the [23 slow-corner violations](../docs/65mhz-a.md#where-the-slow-edges-are) shown in the introductory illustration. |
| [60 MHz](60mhz) | Compare the original library limits with a [0.75 ns transition limit](../docs/qualification.md#same-60-mhz-layout-different-transition-limit). |
| [50 MHz release](Signum-CMOS5L.zip) | Reproduce the original [bridge capture](captures.json), [protocol trial](trial.json) and [UART timing sweep](margin.json). |

Keep the reports with their original layout. Two routes can run identical programs and still have different timing margins.
