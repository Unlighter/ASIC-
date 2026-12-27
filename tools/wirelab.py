"""Text and MCP access to two bounded, reproducible Rivet experiments."""
from pathlib import Path
import argparse
import json
import subprocess
import tempfile
import zlib

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = "ffffffffffff02000000000188b5a51f"+"00"*44
NAMES = ["rx","carrier","queued","tx_enable","tx","reason","crc","field","gap","count","malformed"]
VERDICT = ["none","match","line error","length","bad FCS","filter miss","busy"]


def run(args, work):
    proc = subprocess.run(args,cwd=work,capture_output=True,text=True,timeout=30)
    if proc.returncode:
        raise RuntimeError(proc.stderr[-500:] or proc.stdout[-500:])
    return proc.stdout


def replay(body_hex=DEFAULT, flip=-1, damage=-1, cut=0, mask=0xfff0, filter=0xa510, position=14):
    if len(body_hex)>180 or len(bytes.fromhex(body_hex))!=60:
        raise ValueError("supply 60 bytes without the FCS")
    for x,lo,hi in [(flip,-1,511),(damage,-1,2303),(cut,0,64),
                    (mask,0,65535),(filter,0,65535),(position,0,2047)]:
        if type(x) is not int or not lo<=x<=hi:
            raise ValueError(f"expected integer in {lo}..{hi}")
    data = bytearray.fromhex(body_hex)
    data.extend(zlib.crc32(data).to_bytes(4,"little"))
    if flip>=0:
        data[flip//8] ^= 1 << (flip%8)
    wire = bytearray()
    for byte in b"\x55"*7+b"\xd5"+data:
        for i in range(8):
            b = byte>>i&1
            wire.extend([3-b,3-b,2+b,2+b])
    if damage>=0:
        wire[damage] ^= 1
    del wire[len(wire)-cut:]
    wire.extend(bytes(2730))
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work/"input.raw").write_bytes(wire)
        run(["iverilog","-g2012","-s","frame_tb","-o","sim",ROOT/"src/ethernet.v",ROOT/"test/frame_tb.v"],work)
        result = run(["vvp","sim",f"+mask={mask}",f"+filter={filter}",f"+position={position}"],work)
    trace = [list(map(int,line.split())) for line in result.splitlines()]
    assert len(trace)==len(wire) and all(len(row)==len(NAMES) for row in trace)
    return dict(frame=list(data),damage=damage,cut=cut,mask=mask,filter=filter,position=position),trace


def ethernet(body_hex: str=DEFAULT, flip: int=-1, damage: int=-1, cut: int=0,
             mask: int=65520, filter: int=42256, position: int=14, cursor: int=-1) -> dict[str,object]:
    """Run the actual Ethernet RTL. Supply 60 bytes of hex. Flip one bit after FCS generation or damage one 40 MHz sample. Indices start at zero, -1 disables. Return up to 17 samples around cursor."""
    params,trace = replay(body_hex,flip,damage,cut,mask,filter,position)
    end = 2304-cut
    if cursor==-1:
        cursor = end
    if not 0<=cursor<len(trace):
        raise ValueError("cursor outside trace")
    sent = [(i,row[4]) for i,row in enumerate(trace) if row[3]]
    levels = [v for i,v in sent]
    if sent:
        assert len(sent)==2304 and sent[-1][0]-sent[0][0]==2303
        assert all(levels[j:j+4] in ([1,1,0,0],[0,0,1,1]) for j in range(0,len(sent),4))
    bits = levels[2::4]
    reply = bytes(sum(bit<<k for k,bit in enumerate(bits[j:j+8])) for j in range(0,len(bits),8))
    if reply:
        assert reply[:8]==b"\x55"*7+b"\xd5"
        assert zlib.crc32(reply[8:-4])==int.from_bytes(reply[-4:],"little")
    start = max(0,cursor-8)
    return dict(verdict=VERDICT[trace[end][5]],residue=f"{trace[end-1][6]:08x}",
                field=f"{trace[end][7]:04x}",tx_clock=sent[0][0] if sent else None,
                response_hex=reply[8:].hex(),request_hex=bytes(params["frame"]).hex(),
                start=start,signals=NAMES,samples=trace[start:cursor+9])


def recognize(patterns: dict[str,int]) -> dict[str,object]:
    """Compile hex byte patterns to Relay instructions and prove the resulting ROM against input history."""
    from recognize import compile_rules
    from recognize_proof import prove
    from relay import image
    if len(patterns)>12 or any(len(k)>45 for k in patterns):
        raise ValueError("at most twelve short patterns")
    machine = compile_rules(patterns)
    with tempfile.TemporaryDirectory() as tmp:
        words = prove(machine,folder=Path(tmp),timeout=40)
    return dict(states=len(machine.states),words=words,assembly=machine.source,
                image_hex=image(machine.source).hex(),proof="Yosys SAT base and preservation checks passed")


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode",choices=["ethernet","recognize","mcp"])
    cli.add_argument("parameters",nargs="?",default="{}")
    args = cli.parse_args()
    if args.mode=="mcp":
        from mcp.server.fastmcp import FastMCP
        server = FastMCP("Rivet")
        server.tool()(ethernet)
        server.tool()(recognize)
        server.run(transport="stdio")
    else:
        values = json.loads(args.parameters)
        result = ethernet(**values) if args.mode=="ethernet" else recognize(values)
        print(json.dumps(result,indent=2))
