"""Decode frames at the actual pin clock and vary data between packets."""
from pathlib import Path
from router_vectors import Fixture, examples, save_examples

stream = Path("build/writers.txt").open("w")


def check(key, records, duration, peer):
    source = Path(f"relay/{key}.rr").read_text()
    tx = Fixture(stream,source,a=sum(records,[]))
    wave = bytes(tx.tick() for t in range(duration))
    peer(wave[2:],records)
    assert not tx.queues[0]
    examples[key] = tx.demo()


def unpack(data, want, clocks, width=8, stops=1, brk=0, mark=0):
    if brk:
        start = data.index(0)
        assert data.index(1,start)-start == brk
        data = data[start+brk:]
        assert data.index(0) >= mark
    for value in want:
        start = data.index(0)
        levels = [0]+[(value>>i)&1 for i in range(width)]+[1]*stops
        line = b"".join(bytes([v])*clocks for v in levels)
        assert data[start:start+len(line)]==line,(value,start)
        data = data[start+len(line):]
    return data


def uart(data, rows):
    for value,msb in rows:
        data = unpack(data,[value+256*msb],347,width=9)
    assert all(data)


def lin(data, rows):
    for row in rows:
        total = 0x92 + sum(row)
        while total>255:
            total -= 255
        data = unpack(data,[85,0x92,*row,255-total],1000,brk=14000,mark=2000)
    assert all(data)


def dmx(data, rows):
    for row in rows:
        data = unpack(data,[0,*row],40,stops=2,brk=1000,mark=120)
    assert all(data)


def modbus(data, rows):
    for row in rows:
        payload = [1,3,*row,0,1]
        residue = 65535
        for b in payload:
            residue ^= b
            for _ in range(8):
                residue = (residue>>1) ^ (0xa001 if residue&1 else 0)
        data = unpack(data,payload+list(residue.to_bytes(2,"little")),1000,stops=2)
        assert len(data)>=67200 and all(data[:67200])
    assert all(data)


def mdio(data, rows):
    samples = [y&1 for x,y in zip(data,data[1:]) if not x&2 and y&2]
    expected = bytes(v for row in rows for v in [255]*4+row)
    assert samples==[b>>i&1 for b in expected for i in reversed(range(8))]


check("uart9",[[165,1],[61,0]],9000,uart)
check("lin_master",[[18,52],[255,255],[0,42]],220000,lin)
check("dmx_universe",[[1,42,128,255],[5,4,3,2]],21500,dmx)
check("modbus_request",[[0,42],[128,255]],320000,modbus)
check("mdio_write",[[0x50,0x86,0xab,0xcd],[0x50,0x8a,0x73,0x51]],5700,mdio)
save_examples("writers")
stream.close()
