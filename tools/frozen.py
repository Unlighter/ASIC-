# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Check released source bytes across the public rename.

"""Compare the original inputs to today's files without changing either tree.

Only the leading Signum comment, the project title and one obsolete comment
in primitives.v differ in the frozen inputs. Keep whitespace, directives,
constants and every executable byte in the comparison.
"""
from pathlib import Path
import re
import subprocess


# A comment must begin at byte zero and end at its first closing delimiter.
# Match specific comment forms rather than discarding all source comments.
_VERILOG = re.compile(
    rb"/\*\n \* Copyright \(c\) 2026 Aditya Bhoj\n"
    rb" \* SPDX-License-Identifier: Apache-2\.0\n \*\n"
    rb" \* Signum - (?:(?!\*/).)*?\n \*/\n\n", re.S
)
_HASH = re.compile(
    rb"# Copyright \(c\) 2026 Aditya Bhoj\n"
    rb"# SPDX-License-Identifier: Apache-2\.0\n#\n"
    rb"# Signum - [^\n]+\n(?:#[^\n]*\n)*\n"
)
_OLD_COMMENT = (
    b"// Reach uses the Relay data path and a synchronous 1024 by 32 instruction\n"
    b"// store. Each fetch is followed by a commit or a wait for a handshake.\n"
)


def released_bytes(name):
    return original_input(name, Path(name).read_bytes())


def original_input(name, data):
    path = Path(name)
    if path.suffix == ".v":
        header = _VERILOG.match(data)
        if not header:
            return data
        data = data[header.end():]
    elif path.suffix in (".py", ".w", ".tcl", ".yaml") or path.name == "Makefile":
        data = _HASH.sub(b"", data, count=1)
    if name == "info.yaml":
        return data.replace(b'  title: "Signum"\n', b'  title: "Rivet Weave 2"\n', 1)
    if name == "docs/info.md":
        return data.replace(b"\nSignum runs four", b"\nRivet Weave 2 runs four", 1)
    if name == "src/primitives.v":
        return _OLD_COMMENT + data
    return data


def git(*args):
    return subprocess.check_output(["git", *args])


def inventory(revision, paths):
    items = git("ls-tree", "-r", "-z", revision, "--", *paths)
    return {line.split(b"\t", 1)[1].decode(): line.split(b" ", 1)[0]
            for line in items.split(b"\0") if line}


def check_tree(revision, paths):
    files = inventory(revision, paths)
    if files != inventory("HEAD", paths):
        raise ValueError(f"frozen file inventory differs from {revision}")
    for name in files:
        if git("show", revision + ":" + name) != released_bytes(name):
            raise ValueError(f"changed released input: {name}")
    print(f"Matched {len(files)} inputs at {revision[:7]}")


if __name__ == "__main__":
    base = "4dfcbe14845bfae83ba1cf052544f3cdc612f21f"
    if git("rev-list", "-1", "v2.0.0").decode().strip() != base:
        raise ValueError("unexpected v2.0.0 baseline")
    check_tree(base, [
        "src", "info.yaml", ".github/workflows/gds.yaml", "weave/asm.py",
        "weave/driver.py", "weave/examples/uart.w", "weave/v2/replay.v",
        "test/bank.v", "tools/host.py", "evidence/Weave2-CMOS5L.zip",
        "evidence/Weave2.oas", "evidence/receipt.json",
    ])
    check_tree("ed82cb9ae3ee892677b6134d812dc29196836eb4", ["docs/trial.md", "bench/draw.py"])
