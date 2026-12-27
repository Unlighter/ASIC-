"""Positive and negative controls for the released Relay recognizer."""
from pathlib import Path
from recognize import load, compile_rules
from recognize_proof import prove

for path in sorted(Path("examples/recognize").glob("*.json")):
    machine = load(path)
    print(path.stem, prove(machine), "words verified")

wake = load(Path("examples/recognize/wake.json"))
for edit in [
    ("drop_overlap", "jump s2", "jump s0"),
    ("route_to_a", "send r1 b", "send r1 a"),
    ("wrong_priority", "li r1 17", "li r1 34"),
    ("bad_offset", "xori r0 255", "xori r0 254"),
    ("bypass_match", "jz r0", "jnz r0"),
    ("duplicate", "jump s2", "send r1 b"),
    ("stuck", "jump s0", "jump event0")]:
    prove(wake,edit)
    print(edit[0], "counterexample")

for bad in ({}, {"": 3}, {"00": 256}, {"00": True}, {"00":0,"00 ":1},
            {"11"*16:0}, {f"{x:02x}":x for x in range(16)}):
    try:
        compile_rules(bad)
    except ValueError:
        continue
    raise AssertionError(bad)
