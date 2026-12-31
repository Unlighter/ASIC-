# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - SVG timing windows and VCD exports from the archived gate replay.

"""Run after signum/v2/gates.py. Use --check for a byte-for-byte CI comparison."""
from argparse import ArgumentParser
from hashlib import sha256
from html import escape
from pathlib import Path
import json
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo
from io import BytesIO

SOURCE = Path("build/signum/routed")
DEST = Path("docs/traces")
HASHES = json.loads(Path("evidence/captures.json").read_bytes())
COLORS = ["#5bedaf","#64c5ff","#ffcb73","#c59afe"]


def read(name):
    data = (SOURCE/f"capture{name}.txt").read_bytes()
    if sha256(data).hexdigest() != HASHES[str(name)]:
        raise ValueError(f"Unknown pin trace {name}")
    return [int(line,16) for line in data.splitlines()]


def bits(words, index):
    return [(w >> index) & 1 for w in words]


def bridge():
    project = json.loads(Path("examples/signum-bridge.json").read_bytes())
    changes = {int(row[0]):int(row[1],16)
               for row in map(str.split, project["stim"].splitlines())}
    samples = []
    for tick, w in enumerate(read("bridge")):
        if tick in changes:
            external = changes[tick]
        # The low byte holds the output enables, the next byte the pad drivers.
        q = ((w>>8) & w) | (external & ~w)
        samples.append((q & 0xfd) | ((w>>17) & 2))  # UO2 replaces unused UIO1.
    assert project["hz"] == 50000000 and len(samples) == 27040
    return {label:bits(samples,i) for i,label in enumerate(
        ["RX","SELECT","MOSI","SCK","MISO","TX","SDA","SCL"])}


def usb(index, idle):
    capture = read(index)
    wire = [(w>>8)&3 if w&3 else idle for w in capture]
    return {"DP":bits(wire,0), "DM":bits(wire,1), "DRIVE":bits(capture,0)}


def window(title, subtitle, rows, lo, hi, ticks, spans):
    """Use absolute launch cycles, including the sample at cycle zero."""
    height = 137 + 52*len(rows)
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 {height}" width="1200" height="{height}">',
           f'<title>{escape(title)} · {escape(subtitle)}</title>',
           f'<rect width="1200" height="{height}" fill="#091421" rx="9"/>',
           '<g font-family="DejaVu Sans Mono,monospace" font-size="17">']
    def text(x,y,s,color="#c4d5e5",anchor="start",size=17):
        svg.append(f'<text x="{x:.2f}" y="{y}" font-size="{size}" fill="{color}" text-anchor="{anchor}">{escape(str(s))}</text>')
    def xpos(tick):
        return 171+996*(tick-lo)/(hi-lo)
    text(23,33,title,"#f0f6fc",size=22)
    text(1170,33,subtitle,"#9dc0dc","end",18)
    svg.append('<path d="M0 51H1200" stroke="#243746"/>')
    for t in ticks:
        x = xpos(t)
        svg.append(f'<path d="M{x:.2f} 52V{height-33}" stroke="#284053" stroke-dasharray="4 4"/>')
        text(x,height-13,t,"#93abc1","middle",15)
    text(23,height-13,"Cycle","#93abc1",size=15)
    for i,(a,b,label) in enumerate(spans):
        x,w = xpos(a),xpos(b)-xpos(a)
        color = ["#163754","#12403f"][i%2]
        svg.append(f'<rect x="{x+1:.2f}" y="63" width="{w-2:.2f}" height="29" rx="3" fill="{color}"/>')
        text(x+w/2,83,label,"#dbf8ff","middle",min(17,int(1.48*w/max(1,len(label)))))
    for i,(name,signal) in enumerate(rows):
        color,y = COLORS[i],132+52*i
        text(23,y-5,name,color)
        svg.append(f'<path d="M171 {y}H1167" stroke="#2c4154"/>')
        path = f"M171 {y-24*signal[lo]}"
        for j in range(lo+1,hi):
            if signal[j] != signal[j-1]:
                path += f"H{xpos(j):.2f}V{y-24*signal[j]}"
        path += "H1167"
        svg.append(f'<path d="{path}V{y}H171Z" fill="{color}" fill-opacity=".105"/>')
        svg.append(f'<path d="{path}" fill="none" stroke="{color}" stroke-width="2.4"/>')
    return ("\n".join(svg)+"\n</g></svg>\n").encode()


def vcd(name, mhz, buses):
    lines = ["$timescale 1ps $end", f"$scope module {name} $end"]
    ids = {key:chr(65+i) for i,key in enumerate(buses)}
    for key,code in ids.items():
        lines.append(f"$var wire 1 {code} {key} $end")
    lines.extend(["$upscope $end","$enddefinitions $end"])
    length, = {len(v) for v in buses.values()}
    for i in range(length):
        changes = [f"{values[i]}{ids[key]}" for key,values in buses.items()
                   if i == 0 or values[i]!=values[i-1]]
        if changes or i==length-1:
            lines.append(f"#{round(i*1_000_000/mhz)}")
            lines.extend(changes)
    return ("\n".join(lines)+"\n").encode()


def figures():
    b = bridge()
    start, bit = 10075, 434
    assert [b["TX"][start+bit*i+217] for i in range(10)] == [0,0,1,0,0,0,0,1,1,1]
    fields = ["Start","0","1","0","0","0","0","1","1","Stop"]
    yield "uart.svg", window("UART   /   0xC2", "50 MHz  ·  115,200 baud  ·  8N1",
        [("TX   UIO5",b["TX"])],9700,14800,range(10000,14501,500),
        [(start+bit*i,start+bit*(i+1),k) for i,k in enumerate(fields)])

    edges = [i for i in range(9909,10089) if b["SCK"][i-1] and not b["SCK"][i]]
    assert len(edges)==8
    for line, byte in [("MOSI",0x35),("MISO",0xc2)]:
        assert sum(b[line][t]<<(7-i) for i,t in enumerate(edges))==byte
    yield "spi.svg", window("SPI   /   mode 2", "50 MHz  ·  SCK 2.5 MHz  ·  MSB first",
        [(k.ljust(7)+pin,b[k]) for k,pin in zip(["SELECT","SCK","MOSI","MISO"],["UO2","UIO3","UIO2","UIO4"])],
        9890,10110,range(9900,10101,25),[(t-10,t+10,f"D{7-i}") for i,t in enumerate(edges)])

    edges = [i for i in range(10154,12593) if not b["SCL"][i-1] and b["SCL"][i]]
    assert [b["SDA"][i] for i in edges]==[int(c) for c in "101001000110000100"]
    yield "i2c.svg", window("I²C   /   write to 0x52", "50 MHz  ·  400 kHz nominal  ·  open drain",
        [("SCL   UIO7",b["SCL"]),("SDA   UIO6",b["SDA"])],10000,12900,range(10200,12801,400),
        [(10154,11343,"0x52 + W"),(11343,11468,"ACK"),(11468,12468,"0xC2"),(12468,12593,"ACK")])

    full, low = usb(3,1), usb(4,2)
    for bus, name, rate, fields, axis in [
        (full, "full", "48 MHz  ·  12 Mbit/s", [(171,203,"SYNC"),(203,235,"DATA0"),
         (235,271,"FF"),(271,339,"CRC16"),(339,351,"EOP")], (155,367,range(160,361,25))),
        (low, "low", "24 MHz  ·  1.5 Mbit/s", [(627,755,"SYNC"),(755,883,"NAK"),
         (883,931,"EOP")], (590,970,range(600,961,40)))]:
        assert [i for i,v in enumerate(bus["DRIVE"]) if v]==list(range(fields[0][0],fields[-1][1]))
        yield f"usb-{name}.svg", window(f"USB   /   {name} speed",rate,
            [("D+    UIO0",bus["DP"]),("D−    UIO1",bus["DM"]),("Drive",bus["DRIVE"])],*axis,fields)

    clean, bad = read(1), read(2)
    eth = dict(TX0=bits(clean,8),TX1=bits(clean,9),TX_EN=bits(clean,17),BAD_TX_EN=bits(bad,17))
    assert sum(eth["TX_EN"])==288 and sum(eth["BAD_TX_EN"])==0
    yield "ethernet.svg", window("Ethernet   /   CRC rejection", "50 MHz  ·  two bits per clock",
        [("TX_EN good",eth["TX_EN"]),("TX_EN bad",eth["BAD_TX_EN"]),
         ("TX0   UIO0",eth["TX0"]),("TX1   UIO1",eth["TX1"])],
        0,680,range(0,661,60),[(8,296,"Incoming frame"),(296,353,"57 clk"),(353,641,"Reply · valid FCS only")])

    buf = BytesIO()
    with ZipFile(buf,"w") as archive:
        for key,mhz,signals in [("bridge",50,b),("usb_full",48,full),("usb_low",24,low),("ethernet",50,eth)]:
            archive.writestr(ZipInfo(key+".vcd"),vcd(key,mhz,signals),compress_type=ZIP_DEFLATED)
    yield "Signum-traces.zip",buf.getvalue()


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--check",action="store_true")
    args = cli.parse_args()
    DEST.mkdir(parents=True,exist_ok=True)
    for name,data in figures():
        if args.check and name.endswith(".zip"):
            # zlib versions can produce different streams for identical VCDs.
            with ZipFile(DEST/name) as saved, ZipFile(BytesIO(data)) as actual:
                assert actual.namelist()==saved.namelist()
                for entry in actual.namelist():
                    assert saved.read(entry)==actual.read(entry), entry
        elif args.check:
            assert (DEST/name).read_bytes()==data, name
        else:
            (DEST/name).write_bytes(data)
        print(name, len(data))
