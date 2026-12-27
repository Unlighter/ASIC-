"""Translate selected cones of Yosys simple gates to Lean.

A next-state output starts at the actual D input of its state flop.
Stop at the named cut points only. Reject undriven nets, multiple drivers,
unknown gates or a new dependency instead of silently adding assumptions.
"""
import json
from pathlib import Path
import subprocess
import sys

cache = {}
root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("src")


def netlist(source, top):
    if top not in cache:
        dest = Path(f"build/{top}.json")
        files = f"{root}/*.v" if source == "project" else f"{root}/{source}.v"
        script = (f"read_verilog {files}; hierarchy -check -top {top}; "
                  f"proc; opt; techmap; opt; dffunmap; simplemap; write_json {dest}")
        subprocess.run(["yosys", "-qp", script], check=True)
        cache[top] = json.loads(dest.read_text())["modules"][top]
    return cache[top]


def cone(source, top, name, inputs, output, sequential=False):
    module = netlist(source, top)
    nets = module["netnames"]
    drivers = {}
    for cell in module["cells"].values():
        for p, direction in cell["port_directions"].items():
            if direction == "output":
                for bit in cell["connections"][p]:
                    if bit in drivers:
                        raise ValueError(f"multiple drivers on {bit}")
                    drivers[bit] = (cell["type"], cell["connections"])
    known = {"0": "false", "1": "true"}
    args = []
    for port in inputs.split():
        bits = nets[port]["bits"]
        args.append(f"({port} : BitVec {len(bits)})")
        for i, bit in enumerate(bits):
            if bit in ("0", "1"):
                continue
            assert isinstance(bit, int) and bit not in known
            known[bit] = f"({port}.getLsbD {i})"

    free, lines = [], []

    def expr(bit):
        if bit in known:
            return known[bit]
        gate, ports = drivers[bit]

        def get(key):
            wire, = ports[key]
            if wire == "x":
                # Treat each synthesis don't-care input as a free Boolean.
                free.append(f"(dc.getLsbD {len(free)})")
                return free[-1]
            return expr(wire)

        op = {"$_AND_": "&&", "$_OR_": "||", "$_XOR_": "^^"}
        if gate in op:
            term = f"{get('A')} {op[gate]} {get('B')}"
        elif gate == "$_NOT_":
            term = "!" + get("A")
        elif gate == "$_MUX_":
            term = f"if {get('S')} then {get('B')} else {get('A')}"
        else:
            raise ValueError((name, bit, gate))
        known[bit] = f"w{bit}"
        lines.append(f"  let w{bit} := {term}")
        return known[bit]

    outputs = nets[output]["bits"]
    result = []
    for bit in reversed(outputs):
        if sequential:
            gate, ports = drivers[bit]
            assert gate == "$_DFF_P_" and ports["C"] == nets["clk"]["bits"]
            bit, = ports["D"]
        result.append(f"BitVec.ofBool {expr(bit)}")
    if name in ("toggleD", "nrziD", "savedD", "registerOp", "wirePhase"):
        assert len(free) <= 32
        args.append("(dc : BitVec 32)")
        lines.insert(0,"  let _ := dc")
    else:
        assert not free, name
    print(f"def {name} {' '.join(args)} : BitVec {len(outputs)} :=")
    print("\n".join(lines))
    print("  " + " ++ ".join(result) + "\n")


print("import Std\nnamespace Gates\nset_option maxHeartbeats 12000000\n")

if sys.argv[2:] == ["--reach"]:
    module = "rivet_rmii"
    cone("rmii",module,"dibit","crc rx","next_rx")
    cone("rmii",module,"mayReply","invalid phase count crc type_ok position observed filter mask","eligible")
    cone("rmii",module,"startTx","reset valid previous gap queued pending approve sending sub check index size","sending",True)
    cone("usb","rivet_usb_tx","wirePhase","reset full state start timer ones","timer",True)
    sys.exit(0)
cone("lane", "rivet_bytes", "nx", "fn imm x y", "nx")
cone("lane", "rivet_bytes", "ny", "fn imm x y saved pins", "ny")
cone("usb", "rivet_usb_crc", "crc16", "data bit_in", "data_next")
cone("usb", "rivet_usb_crc", "crc5", "token bit_in", "token_next")
cone("ethernet", "rivet_fcs", "fcs", "crc bit_in", "next_crc")
base = "reset low finish valid pid expect_pid stage action pending_value "
cone("usb", "rivet_usb", "addressD", base + "address", "address", True)
cone("usb", "rivet_usb", "configuredD", base + "configured", "configured", True)
cone("usb", "rivet_usb", "toggleD", base.replace("pending_value ", "") + "toggle1", "toggle1", True)
cone("ethernet", "rivet_ethernet", "lineD", "reset sending symbol sub", "tx_line", True)
cone("usb", "rivet_usb_rx", "acceptedPID", "pid bytes crc5 crc", "good")
cone("usb", "rivet_usb_rx", "packetD",
     "reset muted active bus last phase zeros invalid n ones pid bytes crc5 crc", "valid", True)
cone("usb", "rivet_usb_tx", "stuffBit", "ones", "stuff")
cone("usb", "rivet_usb_tx", "nrziD",
     "reset state timer se0 ones stream j", "j", True)
cone("ethernet", "rivet_ethernet", "acceptedFrame",
     "locked phase n count malformed crc match_type mask position observed filter", "hit")
cone("lane", "rivet_lane", "savedD", "reset abort_cmd swap running pc delay error ins y saved", "saved", True)
cone("lane", "rivet_lane", "publish", "running pc delay fuel ins reserved nr", "publish")
cone("relay", "rivet_register_op", "registerOp", "fn a b", "result")
cone("relay", "rivet_relay", "takes", "ir a", "take")
cone("relay", "rivet_relay", "pinsD", "ir a pads", "masked")
cone("relay", "rivet_relay", "launch", "reset execute host ir", "transfer")
cone("relay", "rivet_relay", "blocks", "ir accepted probe", "stalled")
top = "tt_um_unlighter_rivet"
cone("project", top, "admitHost", "sync last_cs bits crc", "accept")
cone("project", top, "routeCmd", "transfer send_byte packet", "lane_cmd")
cone("project", top, "routeData", "transfer payload packet", "lane_data")
cone("project", top, "leaseValid", "mode packet witness_reply", "select_ok")
cone("project", top, "grantD", "reset issue packet select_ok mode", "mode", True)
cone("project", top, "releasePads", "oe rst_n reset", "uio_oe")
