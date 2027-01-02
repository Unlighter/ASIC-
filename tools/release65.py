"""Collect the verified build 28 files. Run after the checks in make release65."""
from hashlib import sha256
from pathlib import Path
import shutil
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

REPORTS = Path("evidence/signum65")
VIEW = Path("build/layout/signum65")
OUT = Path("build/release65")


def pack():
    OUT.mkdir(parents=True, exist_ok=True)
    sources = {
        "Signum-65MHz-tt_submission.zip": REPORTS / "tt_submission.zip",
        "Signum-65MHz.oas": REPORTS / "Signum.oas",
        "Signum-65MHz.glb": VIEW / "Signum65.glb",
        "Signum-65MHz-Layout.html": VIEW / "Signum65-Layout.html",
        "Signum-65MHz-Placement.png": Path("docs/placement-65.png"),
        "Signum-Map.zip": Path("lab/Signum-Map.zip"),
    }
    reports = OUT / "Signum-65MHz-Reports.zip"
    allowed = set(sources) | {reports.name, "SHA256SUMS"}
    extra = {p.name for p in OUT.iterdir()} - allowed
    if extra:
        raise ValueError(f"Unexpected files in {OUT}: {sorted(extra)}")
    for name, path in sources.items():
        shutil.copyfile(path, OUT / name)
    with ZipFile(reports, "w") as z:
        for path in sorted(REPORTS.iterdir()):
            if path.name not in {"tt_submission.zip", "Signum.oas"}:
                z.writestr(ZipInfo(path.name), path.read_bytes(), compress_type=ZIP_DEFLATED)
    hashes = []
    for name in sorted(allowed - {"SHA256SUMS"}):
        with (OUT / name).open("rb") as f:
            digest = sha256()
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                digest.update(chunk)
        hashes.append(f"{digest.hexdigest()}  {name}\n")
    (OUT / "SHA256SUMS").write_text("".join(hashes))
    print(f"Prepared {len(hashes)} files and SHA256SUMS in {OUT}")


if __name__ == "__main__":
    pack()
