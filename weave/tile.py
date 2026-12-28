"""Materialize a separate 8x4 SRAM candidate under build/weave-tile for Tiny Tapeout."""
from pathlib import Path
from hashlib import sha256
from grid import generate
import json
import shutil
import subprocess
import sys

from argparse import ArgumentParser

cli = ArgumentParser(description=__doc__)
cli.add_argument("--fast",action="store_true",help="50 MHz target and shorter SRAM nets")
fast = cli.parse_args().fast

stage = Path("build/weave-tile")
src = stage/"src"
src.mkdir(parents=True,exist_ok=True)
subprocess.run([sys.executable,"weave/build.py"],check=True)
Path("build/reach").mkdir(exist_ok=True)
subprocess.run([sys.executable,"reach/pdk.py"],check=True)
name = "RM_IHPSG13_1P_256x32_c2_bm_bist"
base = "pdk_dir::libs.ref/sg13cmos5l_sram/"
config = json.loads(Path("src/config.json").read_text())
# Keep SRAM signal pins inward. The first 190 um along the top carry TT I/O.
macros = {}
connections = []
obstructions = []
for i,(x,y) in enumerate(((362.88,34.02),(1127.52,34.02),(362.88,555.66),(1127.52,555.66))):
    macros[f"stations[{i}].core.store.mem"] = dict(location=[x,y],orientation="FS" if i<2 else "N")
    pattern = fr"stations\\?\[{i}\\?\]\.core\.store\.mem"
    # Leave the inward facing signal pin row accessible.
    for layer in ("Metal2","Metal3","Metal4"):
        bottom = y if i < 2 else y+2
        top = y+116.78 if i < 2 else y+118.78
        obstructions.append(f"{layer} {x} {bottom:.2f} {x+416.64:.2f} {top:.2f}")
    for rail in ("VDD!","VDDARRAY!"):
        connections.append(f"{pattern} VPWR VGND {rail} VSS!")

lib = {}
for pvt in ("typ_1p20V_25C","fast_1p32V_m40C","slow_1p08V_125C"):
    lib["*_"+pvt.split("_")[0]+"_*"] = [base+"lib/"+name+"_"+pvt.replace("m40C","m55C")+".lib"]
macro = dict(instances=macros,lib=lib,lef=[base+"lef/"+name+".lef"],
             gds=[base+"gds/"+name+".gds"],spice=[base+"cdl/"+name+".cdl"],
             nl=["dir::macros/"+name+".v"])
lef = Path("build/reach")/(name+".lef")
rev = "e73adb4045731ddec21634146d536380057f6a26"
url = f"https://raw.githubusercontent.com/IHP-GmbH/IHP-Open-PDK/{rev}/ihp-sg13g2/libs.ref/sg13g2_sram/lef/{name}.lef"
if not lef.exists():
    subprocess.run(["curl","--retry","4","-fsSL",url,"-o",lef],check=True)
if sha256(lef.read_bytes()).hexdigest() != "2f1e886f5c363d743da550c5d255b9f31dd62569dda1405a64e2c90b2278127f":
    raise ValueError("SRAM abstract changed")
(src/"supply.tcl").write_text(generate(lef.read_text(),macros))
config.update(ROUTING_OBSTRUCTIONS=obstructions,PDN_CFG="dir::supply.tcl",CLOCK_PERIOD=25,SYNTH_STRATEGY="AREA 0",PL_TARGET_DENSITY_PCT=56,
              STA_MACRO_PRIORITIZE_NL=False,MACROS={name:macro},
              PDN_MACRO_CONNECTIONS=connections,PDN_VPITCH=44.96,
              PDN_VSPACING=3.52,PDN_VOFFSET=6.15,PDN_HORIZONTAL_HALO=2,
              PDN_VERTICAL_HALO=0.48,FP_MACRO_HORIZONTAL_HALO=2,
              FP_MACRO_VERTICAL_HALO=0.48,GRT_MACRO_EXTENSION=2,
              RUN_MAGIC_DRC=False,ERROR_ON_ILLEGAL_OVERLAPS=False,
              RUN_KLAYOUT_DRC=True,KLAYOUT_DRC_RUNSET="pdk_dir::libs.tech/klayout/tech/drc/ihp-sg13cmos5l.drc")
if fast:
    # The shared clock port also drives the macro clock tree. Avoid long
    # cascades of repeaters on that trunk and on inter-engine uploads.
    # The explicit SRAM data drivers below isolate the local pin loads.
    config.update(CLOCK_PERIOD=20,
                  CTS_CLK_MAX_WIRE_LENGTH=270,
                  PL_RESIZER_HOLD_SLACK_MARGIN=0.17,
                  GRT_RESIZER_HOLD_SLACK_MARGIN=0.17,
                  DESIGN_REPAIR_MAX_WIRE_LENGTH=205,
                  DESIGN_REPAIR_MAX_SLEW_PCT=62,
                  DESIGN_REPAIR_MAX_CAP_PCT=48,
                  GRT_DESIGN_REPAIR_MAX_WIRE_LENGTH=190,
                  GRT_DESIGN_REPAIR_MAX_SLEW_PCT=62,
                  GRT_DESIGN_REPAIR_MAX_CAP_PCT=48)
(src/"config.json").write_text(json.dumps(config,indent=2)+"\n")
(src/"macros").mkdir(exist_ok=True)
model = (Path("build/reach")/(name+".v")).read_text()
# Preserve the PDK license and declarations, omit simulation code for synthesis.
decl = model.split("// ---- Simulation-only check",1)[0]
decl = "".join(line for line in decl.splitlines(keepends=True) if "timescale" not in line)
assert decl.endswith("\n\n") and "module "+name in decl and "endmodule" not in decl
(src/"macros"/(name+".v")).write_text(decl+"endmodule\n")
modules = "control engine station primitives top".split()
for module in modules:
    text = Path("build/weave",module+".v").read_text()
    if module=="primitives":
        text = text.split("\x60ifdef REACH_IHP")[0]+text.split("\x60ifdef REACH_IHP")[1].split("\x60else")[0]+text.split("\x60endif")[1]
        if fast:
            # Isolate the macro from decoder fanout. Give the remote upload
            # mux a dedicated final driver on each SRAM write-data bit.
            port = ".A_DIN(data), .A_DOUT(result)"
            assert text.count(port) == 1 and text.count(name+" mem(") == 1
            drivers = """wire [31:0] din, dout;
    genvar bit_index;
    generate for (bit_index=0; bit_index<32; bit_index=bit_index+1) begin : port_buffers
        (* keep *) sg13cmos5l_buf_4 wr(.A(data[bit_index]), .X(din[bit_index]));
        (* keep *) sg13cmos5l_buf_4 rd(.A(dout[bit_index]), .X(result[bit_index]));
    end endgenerate
    """
            text = text.replace(port,".A_DIN(din), .A_DOUT(dout)")
            text = text.replace(name+" mem(",drivers+name+" mem(")
    (src/(module+".v")).write_text(text.replace("tt_um_unlighter_rivet","tt_um_unlighter_weave"))

info = Path("info.yaml").read_text().split("  source_files:")[0]
info = info.replace('title: "Rivet"', 'title: "Rivet Weave"').replace("tt_um_unlighter_rivet","tt_um_unlighter_weave")
info = info.replace(info.split("  description: ")[1].splitlines()[0],
                    '"Four programmable protocol engines with traps and private SRAM"')
info += "  source_files:\n" + "".join(f'    - "{m}.v"\n' for m in modules)
info += "\npinout:\n"
for port, names in [
    ("ui", "MOSI SCK CS_n probe0 probe1 probe2 probe3 shared"),
    ("uo", "MISO marker0 marker1 marker2 marker3 active handling bad_frame"),
    ("uio", "A0 A1 B0 B1 C0 C1 D0 D1")]:
    info += "".join(f'  {port}[{i}]: "{label}"\n' for i,label in enumerate(names.split()))
if fast:
    info = info.replace("40000000","50000000")
(stage/"info.yaml").write_text(info+"\nyaml_version: 6\n")
(stage/"docs").mkdir(exist_ok=True)
shutil.copy("weave/info.md", stage/"docs/info.md")
test = stage/"test"
test.mkdir(exist_ok=True)
for path in Path("build/reach").glob("RM_*.v"):
    shutil.copy(path,test/path.name)
tb = Path("test/tb.v").read_text().replace("tt_um_unlighter_rivet","tt_um_unlighter_weave")
(test/"tb.v").write_text(tb)
make = Path("test/Makefile").read_text()
make = make.replace("lane.v witness.v usb.v ethernet.v relay.v project.v"," ".join(m+".v" for m in modules))
make = make.replace("COCOTB_TEST_MODULES = test", """COCOTB_TEST_MODULES = peers
export COCOTB_TEST_FILTER = peers[.][id]
export PYTHONPATH := $(CURDIR)/../tools:$(CURDIR)/../weave:$(PYTHONPATH)
COMPILE_ARGS += -DFUNCTIONAL
VERILOG_SOURCES += $(wildcard $(CURDIR)/RM_*.v)""")
if fast:
    make = make.replace("export COCOTB_TEST_FILTER = peers[.][id]","export WEAVE_PERIOD_PS = 20000")
    make = make.replace("COCOTB_TEST_MODULES = peers", "COCOTB_TEST_MODULES = peers,bus")
    # The staged RTL now instantiates the same IHP buffers as the netlist.
    cells = [line for line in make.splitlines() if "libs.ref/sg13cmos5l_stdcell/" in line]
    assert len(cells) == 2
    make = make.replace("# RTL simulation:", "# RTL simulation:\n"+"\n".join(cells))
(test/"Makefile").write_text(make)
