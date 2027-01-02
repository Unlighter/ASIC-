"""Compare the original inputs to today's files without changing either tree.

Reverse the documented identifier and harness changes. Check each build's physical
configuration independently. The 50 MHz release and 65 MHz design differ.
The resulting bytes must match the original Git objects and SHA-256 receipt.
This conversion applies only to the original 50 MHz files.
"""
from pathlib import Path
from hashlib import sha256
from zipfile import ZipFile
import subprocess


# Literal identifiers in archived masks, receipts and the Ethernet test frame.
# Keep these together so a rename never rewrites an input to an old measurement.
RELEASE_TOP = "tt_um_unlighter_weave2"
RELEASE_ART = "rivet_portrait"
RELEASE_LANE = "tools/rivet.py"
RELEASE_PROGRAMS = "weave/"
RELEASE_PAYLOAD = b"RIVET"


# The 50 MHz tag predates the template credits and retained this testbench note.
TEMPLATE_CREDIT = b"Adapted for Signum from the Tiny Tapeout Verilog template.\n\n"
TB_NOTE = b'/* This testbench just instantiates the module and makes some convenient wires\n   that can be driven / tested by the cocotb test.py.\n*/\n'


def template_body(name, data):
    if name in {"info.yaml", ".github/workflows/gds.yaml", "test/Makefile", "test/test.py"}:
        prefix = b"# " + TEMPLATE_CREDIT
    elif name == "test/tb.v":
        prefix = b"// " + TEMPLATE_CREDIT
    else:
        return data
    if not data.startswith(prefix):
        raise ValueError(f"missing template credit in {name}")
    body = data[len(prefix):]
    if name == "test/tb.v":
        body = body.replace(b"module tb ();", TB_NOTE + b"module tb ();", 1)
    return body


_OLD_COMMENT = (
    b"// Reach uses the Relay data path and a synchronous 1024 by 32 instruction\n"
    b"// store. Each fetch is followed by a commit or a wait for a handshake.\n"
)


def current_path(name):
    """Resolve an original tag or receipt path in a current checkout."""
    if name.startswith(RELEASE_PROGRAMS):
        return "signum/" + name.removeprefix(RELEASE_PROGRAMS)
    return {
        RELEASE_LANE: "tools/lane.py",
        "evidence/Weave2-CMOS5L.zip": "evidence/Signum-CMOS5L.zip",
        "evidence/Weave2.oas": "evidence/Signum.oas",
    }.get(name, name)


# These are literal fragments from the two versions. Any other difference
# survives reconstruction and fails the original digest or Git comparison.
_RENAMES = {
    "info.yaml": [('  title: "Signum"', '  title: "Rivet Weave 2"'),
                  ("clock_hz: 65000000", "clock_hz: 50000000")],
    "docs/info.md": [
        ("Signum runs four", "Rivet Weave 2 runs four"),
        ("in signum/examples", "in weave/examples"),
        ("in docs/isa.md", "in docs/weave.md"),
    ],
    "docs/trial.md": [
        ("[Signum v2.0.0](https://github.com/Unlighter/Signum/",
         "[Weave 2 v2.0.0](https://github.com/Unlighter/ASIC-/"),
        ("released Signum examples", "released Weave 2 examples"),
    ],
    "test/Makefile": [
        ("peers,bus,links,qualification", "peers,bus,links"),
        ("SIGNUM_PERIOD_PS = 15384", "WEAVE_PERIOD_PS = 20000"),
        ("$(CURDIR)/../signum/v2:$(CURDIR)/../tools:$(CURDIR)/../signum:$(CURDIR)/../bench:",
         "$(CURDIR)/../weave/v2:$(CURDIR)/../tools:$(CURDIR)/../weave:"),
    ],
    "test/tb.v": [("$dumpvars(1, tb)", "$dumpvars(0, tb)")],
    "boot/slots.py": [
        ("from lane import assemble", "from rivet import assemble"),
        ('choices=["relay","signum"]', 'choices=["relay","weave"]'),
        ('args.target=="signum"', 'args.target=="weave"'),
        ("from signum/driver.py", "from weave/driver.py"),
    ],
    "tools/rivet.py": [("Two-lane assembler and image writer", "Rivet assembler and image writer")],
    "tools/relay.py": [("the archived Relay register machine", "the Rivet Relay register machine")],
    "weave/asm.py": [("for one Signum station", "for one Weave station")],
    "weave/read_register.py": [("for a Signum station", "for a Weave station")],
    "weave/stream.py": [("per-symbol Signum image", "per-symbol Weave image")],
}


def released_bytes(name):
    return original_input(name, Path(current_path(name)).read_bytes())


def original_input(name, data):
    if name == "src/config.json":
        # No claim of continuity between placements. Pin the new recipe
        # separately and verify the historical recipe against its receipt.
        if sha256(data).hexdigest() != "92145fe111099a17e774e3ba4befad0f93562f394a6d12be591920d0f5d203e2":
            raise ValueError("review the changed physical design recipe")
        with ZipFile("evidence/Signum-CMOS5L.zip") as archive:
            return archive.read(name)
    data = template_body(name, data)
    for current, original in _RENAMES.get(name, ()):
        if data.count(current.encode()) != 1:
            raise ValueError(f"unexpected text in {current_path(name)}: {current!r}")
        data = data.replace(current.encode(), original.encode(), 1)
    if name.startswith("src/") or name in (
            "info.yaml", "test/tb.v", "test/bank.v", "weave/v2/replay.v",
            "weave/peers.py", "weave/bus.py"):
        for new, old in (
            (b"tt_um_unlighter_signum", b"tt_um_unlighter_weave2"),
            (b"signum_register_op", b"rivet_register_op"),
            (b"signum_bank", b"rivet_bank"),
            (b"signum_", b"weave_"),
            (b"Signum $rail", b"Weave $rail"),
            (b"SIGNUM_", b"WEAVE_"),
        ):
            data = data.replace(new, old)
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
    expected = {current_path(name): mode for name, mode in files.items()}
    if expected != inventory("HEAD", [current_path(p) for p in paths]):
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
