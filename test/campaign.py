"""Single-site operator substitutions with a baseline gate and fail-closed scoring."""
import csv
import re
import subprocess
from collections import Counter
from pathlib import Path

out = Path("build/campaign")
out.mkdir(exist_ok=True)
# Omit <= (also the Verilog assignment operator), part-select +: and
# arithmetic in declarations. Work on executable source before FORMAL.
edits = {"==": "!=", "!=": "==", "&&": "||", "||": "&&", "^": "|",
         "+": "-", "-": "+", ">=": "<", ">": "<=", "<": ">="}
operator = re.compile(r"==|!=|&&|\|\||\^|\+(?!:)|-|>=|(?<![<>])[<>](?![<>=])")


def candidates(text):
    for i, line in enumerate(text.splitlines(), 1):
        if line.startswith("`ifdef FORMAL"):
            break
        code = line.partition("//")[0]
        for m in operator.finditer(code):
            yield i, m.start(), m.group(), edits[m.group()]


def trial(source, body, mutation=None):
    rtl = out / (source + ".v")
    rtl.write_text(body)
    exe = out / source
    if source == "lane":
        options = ["-s", "lane_tb", "test/lane_tb.v"]
    else:
        trace = "usb" if source == "usb" else "mac"
        options = ["-s", "repeat_tb", f"-DROWS={counts[trace]}", "test/repeat.v"]
        if source == "usb":
            options.append("-DUSB")
    subprocess.run(["iverilog", "-g2012", "-o", exe, *options, rtl], check=True, timeout=30)
    p = subprocess.run(["vvp", exe], text=True, capture_output=True, timeout=90)
    log = p.stdout + p.stderr
    if "ERROR:" in log or "WARNING:" in log:
        raise RuntimeError(log)
    if p.returncode == 0 and f"Compared {counts[source]} " in log:
        return 0
    mismatch = re.search(r"FATAL: test/(?:lane_tb|repeat)\.v:\d+: cycle\s+(\d+) got \w+ want \w+", log)
    if mutation and p.returncode == 1 and mismatch:
        return int(mismatch[1])
    raise RuntimeError(f"inconclusive {source} {mutation}\n{log}")


counts = {}
for file, trace in (("lane", "cycles.txt"), ("usb", "usb.mem"), ("mac", "mac.mem")):
    data = Path("build", trace).read_bytes()
    if not data or (file != "lane" and re.search(b"[^01\\n]", data)):
        raise ValueError(f"invalid baseline {trace}")
    counts[file] = data.count(b"\n")
counts["ethernet"] = counts["mac"]
totals = Counter()
with (out / "results.csv").open("w", newline="") as f:
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow(["module", "line", "column", "original", "mutant", "outcome", "first_difference"])
    for name in ("ethernet", "usb", "lane"):
        source = Path(f"src/{name}.v").read_text()
        trial(name, source)
        lines = source.splitlines(keepends=True)
        summary = Counter()
        for i, column, before, after in candidates(source):
            line = lines[i-1]
            lines[i-1] = line[:column] + after + line[column+len(before):]
            cycle = trial(name, "".join(lines), (i, column))
            lines[i-1] = line
            result = "detected" if cycle else "survived"
            writer.writerow([name, i, column+1, before, after, result, cycle or ""])
            f.flush()
            summary[result] += 1
        print(name, dict(summary), flush=True)
        totals.update(summary)
print("All operators", dict(totals))
if totals["detected"] < 362 or totals["survived"]:
    raise SystemExit("review surviving mutations or reduced coverage")
