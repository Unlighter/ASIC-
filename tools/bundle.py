"""Make a self-contained bench with no build-time dependencies."""
from pathlib import Path
import json

lab = Path("lab")
page = (lab / "index.html").read_text()
page = page.replace('<link rel="stylesheet" href="scope.css">',
                    "<style>" + (lab / "scope.css").read_text() + "</style>")
library = {p.stem: p.read_text() for p in sorted(Path("firmware").glob("*.rv"))}
examples = "const library = " + json.dumps(library, indent=2).replace("<", "\\u003c") + ";\n"
Path("build/examples.js").write_text(examples)
for script in ["presets.js", "witness.js", "bench.js", "scope.js",
               "machine.js", "examples.js", "studio.js", "captures.js", "pins.js"]:
    page = page.replace(f'<script src="{script}"></script>',
                        "<script>" + (examples if script == "examples.js" else (lab / script).read_text()) + "</script>")
Path("build/Rivet.html").write_text(page)
