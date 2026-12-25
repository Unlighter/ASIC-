"""Make a self-contained bench with no build-time dependencies."""
from pathlib import Path

lab = Path("lab")
page = (lab / "index.html").read_text()
page = page.replace('<link rel="stylesheet" href="scope.css">',
                    "<style>" + (lab / "scope.css").read_text() + "</style>")
page = page.replace('<script src="scope.js"></script>',
                    "<script>" + (lab / "scope.js").read_text() + "</script>")
Path("build/Rivet.html").write_text(page)
