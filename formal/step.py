"""One arbitrary edge of the router, including the complete register file."""
from pathlib import Path
import subprocess

source = Path("src/relay.v").read_text()
monitor = Path("formal/step.vh").read_text()
script = ("read_verilog -formal -sv build/step.sv; prep -top rivet_relay -flatten; "
          "memory_map; opt; chformal -lower; "
          "sat -seq 2 -prove-asserts -prove-skip 1 -verify -show-ports")
for case, rtl in [("refinement", source),
                  ("priority", source.replace("execute && !host", "execute && host")),
                  ("pointer", source.replace("pc + 1'b1", "pc - 1'b1")),
                  ("subtract", source.replace("result = a - b", "result = b - a"))]:
    model = rtl.replace("endmodule", monitor + "\nendmodule", 1)
    Path("build/step.sv").write_text(model)
    log = Path(f"build/{case}.log")
    run = subprocess.run(["yosys", "-ql", log, "-p", script], capture_output=True)
    passed = case == "refinement"
    expected = "no model found: SUCCESS!" if passed else "model found: FAIL!"
    if (run.returncode == 0) != passed or expected not in log.read_text():
        raise RuntimeError(f"unexpected {case} outcome, see {log}\n{run.stderr.decode()[-500:]}")
    print(case, "proved" if passed else "counterexample")
