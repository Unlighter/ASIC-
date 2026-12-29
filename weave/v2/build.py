"""Stage this variant without modifying either of the released source trees."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("--tile", action="store_true")
physical = cli.parse_args().tile
source = Path("weave/v2")
tests = "peers,bus,links"
if physical:
    subprocess.run([sys.executable, "weave/tile.py", "--fast"], check=True)
    stage = Path("build/weave-tile")
    dest = stage/"src"
    top = "tt_um_unlighter_weave2"
    config = json.loads((dest/"config.json").read_text())
    # Prevent isolated clusters along the outer side of each SRAM.
    # Keep the rows for the PDN and fillers, and the inward pin rows open.
    quiet = []
    for spec in config["MACROS"].values():
        for instance in spec["instances"].values():
            x,y = instance["location"]
            bottom,upper = (3.78,y) if instance["orientation"]=="FS" else (round(y+118.78,2),706.86)
            quiet.append([x,bottom,round(x+416.64,2),upper])
    config.update(CLOCK_PERIOD=20, PL_TARGET_DENSITY_PCT=44,
                  PL_SOFT_OBSTRUCTIONS=quiet, CTS_OBSTRUCTION_AWARE=True,
                  # The smallest repeater missed the SRAM input transition limit
                  # and overloaded two long data nets after detailed routing.
                  EXTRA_EXCLUDED_CELLS=["sg13cmos5l_buf_1"],
                  # Leave hold headroom for routed cross-station mailbox nets.
                  DESIGN_REPAIR_MAX_WIRE_LENGTH=205, GRT_DESIGN_REPAIR_MAX_WIRE_LENGTH=190,
                  CTS_CLK_MAX_WIRE_LENGTH=210,
                  PL_RESIZER_HOLD_SLACK_MARGIN=0.21, GRT_RESIZER_HOLD_SLACK_MARGIN=0.24)
    (dest/"config.json").write_text(json.dumps(config, indent=2)+"\n")
    info = (stage/"info.yaml").read_text()
    for before, after in (
        ("tt_um_unlighter_weave", top), ("Rivet Weave", "Rivet Weave 2"),
        ('    - "top.v"', '    - "top.v"\n    - "flash.v"\n    - "wire.v"'),
        ('"MOSI"', '"MOSI or boot"'), ('"probe0"', '"probe0 or flash MISO"'),
        ('"marker0"', '"marker0 or flash clock"'), ('"marker1"', '"marker1 or flash MOSI"'),
        ('"bad_frame"', '"bad frame or flash CS_n"'), ('"marker3"', '"marker3 or symbol output"'),
        ('"shared"', '"shared or valid"'), ('"D0"', '"D0 or RX0"'), ('"D1"', '"D1 or RX1"')
    ):
        assert before in info
        info = info.replace(before, after)
    (stage/"info.yaml").write_text(info)
    doc = stage/"docs/info.md"
    doc.write_text(doc.read_text().replace("There is no on-chip flash loader.",
        "Hold UI0 low for host startup.")+"\n"+(source/"pins.md").read_text())
    tb = stage/"test/tb.v"
    tb.write_text(tb.read_text().replace("tt_um_unlighter_weave", top))
    make = stage/"test/Makefile"
    make.write_text(make.read_text().replace("primitives.v top.v", "primitives.v top.v flash.v wire.v")
        .replace("peers,bus", tests).replace("../tools:", "../boot:$(CURDIR)/../weave/v2:$(CURDIR)/../tools:"))
else:
    subprocess.run([sys.executable, "weave/build.py"], check=True)
    dest = Path("build/weave2")
    dest.mkdir(exist_ok=True, parents=True)
    for file in ("primitives.v", "control.v", "engine.v"):
        shutil.copy(Path("build/weave")/file, dest/file)
    top = "tt_um_unlighter_rivet"

for name in ("top.v", "station.v", "flash.v", "wire.v"):
    text = (source/name).read_text().replace("tt_um_unlighter_weave2", top)
    (dest/name).write_text(text)
