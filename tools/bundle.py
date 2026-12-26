"""Make a self-contained bench with no build-time dependencies."""
from pathlib import Path
import json
from wavecode import library as line_programs
from record import records
from structured import programs as structured_programs

lab = Path("lab")
page = (lab / "index.html").read_text()
page = page.replace('<link rel="stylesheet" href="scope.css">',
                    "<style>" + (lab / "scope.css").read_text() + "</style>")
library = {p.stem: p.read_text() for p in sorted(Path("firmware").glob("*.rv"))}
examples = "const library = " + json.dumps(library, indent=2).replace("<", "\\u003c") + ";\n"
Path("build/examples.js").write_text(examples)
sources = {p.stem: p.read_text() for p in sorted(Path("relay").glob("*.rr"))}
waves = {**line_programs(), **records(), **structured_programs()}
if sources.keys() & waves.keys():
    raise ValueError("ambiguous Relay image name")
routers = "const routers = " + json.dumps({**sources, **waves}, indent=2).replace("<", "\\u003c") + ";\n"
Path("build/routers.js").write_text(routers)
programs = {p.stem: p.read_text() for p in sorted(Path("programs").glob("*.rpy"))}
rules = "const rules = " + json.dumps(programs, indent=2).replace("<", "\\u003c") + ";\n"
Path("build/rules.js").write_text(rules)
generated = {"examples.js": examples, "routers.js": routers, "rules.js": rules}
for script in ["presets.js", "witness.js", "burst.js", "bench.js", "scope.js",
               "machine.js", "examples.js", "studio.js", "captures.js", "pins.js", "router.js", "routers.js", "cases.js", "rules.js", "structured.js", "routebench.js"]:
    page = page.replace(f'<script src="{script}"></script>',
                        "<script>" + (generated[script] if script in generated else (lab / script).read_text()) + "</script>")
Path("build/Rivet.html").write_text(page)
