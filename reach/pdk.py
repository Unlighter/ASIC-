"""Fetch only the two functional SRAM models. CMOS5L links the G2 SRAM directory."""
from hashlib import sha256
from pathlib import Path
import subprocess

rev = "e73adb4045731ddec21634146d536380057f6a26"
base = f"https://raw.githubusercontent.com/IHP-GmbH/IHP-Open-PDK/{rev}/ihp-sg13g2/libs.ref/sg13g2_sram/verilog/"
models = {
    "RM_IHPSG13_1P_256x32_c2_bm_bist.v": "074beaf0e84f5ed4f770b2304cf1907a2252ac20d550b8a219c7df1278687bb2",
    "RM_IHPSG13_1P_core_behavioral_bm_bist.v": "d0a6258f8e9c93d1d5b1f78c0a1d66f30d28b1ad8037e5e07f53d1a4e3670b12",
}
for name, digest in models.items():
    path = Path("build/reach")/name
    if not path.exists():
        subprocess.run(["curl","--retry","4","-fsSL",base+name,"-o",path],check=True)
    if sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError("wrong model "+name)
