"""Check specific plausible regressions in the recorder, without editing RTL."""
from pathlib import Path
import subprocess

source = Path("src/witness.v").read_text()
directory = Path("build/mutants")
directory.mkdir(exist_ok=True)

# A compilation error, timeout or an unrelated fatal error is never a kill.
cases = {
    "ignore-mask": ("& mask);", "& 4'hf);"),
    "ignore-msb": ("& mask);", "& mask & 4'h7);"),
    "mask-inverted": ("& mask);", "& ~mask);"),
    "early-end": ("age == row[11:0]", "age + 1'b1 == row[11:0]"),
    "skip-first": ("end else if (mismatch)", "end else if (1'b0)"),
    "accept-extra": ("if (trigger) begin\n                        fault <= 4;",
                     "if (1'b0) begin\n                        fault <= 4;"),
    "ignore-short": ("!trigger || mismatch", "mismatch"),
    "swap-cause": ("!trigger ? 3 : 2", "!trigger ? 2 : 3"),
    "truncate-address": ("index <= split[5:0]", "index <= split[4:0]"),
    "flip-response": ("wave <= row[15:12]", "wave <= row[15:12] ^ 4'd1"),
    "truncate-offset": ("reply = {4'b0,age}", "reply = {5'b0,age[10:0]}"),
    "miscount": ("passes <= passes + 1'b1", "passes <= passes + 2'd2"),
    "swap-diagnostic": ("index,expected,seen", "index,seen,expected"),
    "wrong-append": ("{9'b0,size} : 16'he021", "{9'b0,size}+1'b1 : 16'he021"),
}
for name, (before, after) in cases.items():
    assert before in source, name
    file = directory / (name + ".v")
    file.write_text(source.replace(before, after, 1))
    exe = file.with_suffix(".vvp")
    subprocess.run(["iverilog", "-g2012", "-s", "window_tb", "-o", exe,
                    "test/window_tb.v", file], check=True)
    proc = subprocess.run(["vvp", exe], text=True, capture_output=True, timeout=60)
    log = proc.stdout + proc.stderr
    file.with_suffix(".log").write_text(log)
    if proc.returncode != 1 or "FATAL: test/window_tb.v" not in log or not (
            "window " in log or "wrong append result" in log):
        raise RuntimeError(f"{name} survived or check was inconclusive\n{log}")
    print(f"{name:20} {log.splitlines()[0]}")
