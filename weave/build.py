"""Stage both existing Rivet primitives by source identity."""
from pathlib import Path
out = Path("build/weave")
out.mkdir(exist_ok=True,parents=True)
for name in ("top","station","engine","control"):
    (out/(name+".v")).write_text(Path("weave/"+name+".v").read_text().replace("tt_um_unlighter_weave","tt_um_unlighter_rivet"))
alu = Path("src/relay.v").read_text()
bank = Path("reach/core.v").read_text().split("module rivet_reach")[0]
(out/"primitives.v").write_text(bank+alu[alu.index("module rivet_register_op"):])
