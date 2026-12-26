"""Independent peers first, then compare their entire run with Icarus."""
import json
import random
from pathlib import Path

from model import Engine
from rivet import Image, assemble

fw = {p.stem: assemble(p.read_text()) for p in sorted(Path("firmware").glob("*.rv"))}
for name, image in fw.items():
    Path(f"build/{name}.bin").write_bytes(image.packed())
stream = Path("build/cycles.txt").open("w")
core = Engine()
traces = {}
spans = []
cycle = 0
covered = set()


def tick(pins=15, cmd=None, data=0, reset=False):
    global cycle
    cycle += 1
    # Command predicates see the state before the issue edge.
    used = len(core.staging) if core.staging is not None else -1
    reply = 0
    if cmd == 1:
        reply = 0xe002 if core.pending else 0x5a01
    elif cmd == 2:
        reply = used if 0 <= used < 32 else 0xe003
    elif cmd == 3:
        reply = 0x5a03 if used == 32 else 0xe004
    elif cmd == 4:
        reply = 0x5a04
    elif cmd == 5:
        reply = 0x5a05 if len(core.tx) < 4 else 0xe005
    elif cmd == 6:
        reply = core.rx[0] if core.rx else 0xe006
    if reset:
        core.__init__()
    else:
        if core.running:
            covered.add(core.image.words[core.pc] >> 12)
        core.step(pins, cmd, data)
    value = 0
    for n, width in [(core.epoch, 8), (core.pc, 5), (core.fault, 4),
                     (core.drive, 4), (core.oe, 4), (len(core.tx), 3),
                     (len(core.rx), 3), (core.running, 1), (core.duration, 16),
                     (core.x, 8), (core.y, 8), (core.saved, 8), (core.rx[0] if core.rx else 0, 16)]:
        assert 0 <= n < 1 << width
        value = (value << width) | n
    bus = 0 if cmd is None else 128 + cmd
    print(f"{int(reset)} {bus:x} {data:x} {pins:x} {value:022x} {reply:04x}", file=stream)
    return core.drive


def install(image, queue=(), fresh=True):
    if fresh:
        tick(reset=True)
    tick(cmd=1)
    for w in image.words:
        tick(cmd=2, data=w)
    for byte in queue:
        tick(cmd=5, data=byte)
    tick(cmd=3, data=image.od)
    tick()


def run(name, byte, source, limit=5000, trace=None):
    install(fw[name], [] if byte is None else [byte])
    rows = []
    for t in range(limit):
        p = source(t)
        tick(p)
        rows.append([core.pc, p, core.drive, core.oe, core.fault, len(core.rx)])
        if core.fault or core.duration:
            break
    else:
        raise AssertionError(name)
    if trace:
        traces[trace] = rows
        if name in ("uart_tx", "uart40_tx", "spi0", "spi1", "spi2", "spi3"):
            spans.append((name,byte,cycle-len(rows),cycle))
    return rows


def bits(n, msb=False):
    return [n >> (7-i if msb else i) & 1 for i in range(8)]


def serial():
    for byte in (0, 1, 0x55, 0xa6, 0xff):
        frame = [0] + bits(byte) + [1]
        rows = run("uart_tx", byte, lambda t: 0, trace="UART TX")
        assert [r[2] for r in rows[2:-1]] == [b for b in frame for _ in range(217)]
        for period in (212, 217, 222):
            for stop in [0, 1]:
                install(fw["uart_rx"])
                for level in [0] + bits(byte) + [stop]:
                    for _ in range(period):
                        tick(level)
                assert (core.fault, list(core.rx)) == ((0, [256+byte]) if stop else (4, []))
        for mode in range(4):
            cpol, cpha = divmod(mode, 2)
            def peer(t):
                return (bits(0x96, True)[min(7, max(0, t-10)//24)] << 2)
            rows = run(f"spi{mode}", byte, peer, trace=f"SPI {mode}")
            assert list(core.rx) == [0x196]
            sampled = []
            edges = []
            for t, (a, b) in enumerate(zip(rows, rows[1:]), 1):
                if (a[2] ^ b[2]) & 2:
                    assert b[2] & 8 == 0
                    edges.append(t)
                    if (b[2] >> 1 & 1) == (cpol ^ cpha ^ 1):
                        sampled.append(b[2] & 1)
            assert sampled == bits(byte, True)
            assert len(edges) == 16 and all(y-x == 12 for x,y in zip(edges,edges[1:]))


def i2c():
    for rate, minimum in [("100", 250), ("400", 63), ("40_100", 400), ("40_400", 100)]:
        for scenario in ["ACK", "NACK", "arbitration", "stretch", "stuck"]:
            previous, clocks, levels, held = 1, [], [], 0
            def peer(t):
                nonlocal previous, held
                assert not core.drive
                scl = int(not (core.oe & 2))
                sda = int(not (core.oe & 1))
                if not previous and len(clocks) == 8 and scenario != "NACK":
                    sda = 0
                if not previous and not clocks and scenario == "arbitration":
                    sda = 0
                if scl and not previous:
                    if scenario == "stuck" or (scenario == "stretch" and held < 65):
                        held += 1
                        scl = 0
                    else:
                        clocks.append(t)
                        levels.append(sda)
                if scl and len(clocks) == 9 and scenario != "NACK":
                    sda = 0
                if scl and len(clocks) == 1 and scenario == "arbitration":
                    sda = 0
                previous = scl
                return 2*scl + sda
            run("i2c"+str(rate), 0xa0, peer, trace=f"I2C {rate} {scenario}")
            if scenario in ("arbitration", "stuck"):
                assert core.fault == (4 if scenario == "arbitration" else 3)
                assert not core.rx and core.oe == 0 and len(clocks) <= 1
            else:
                assert core.fault == 0 and list(core.rx) == [256+int(scenario == "NACK")]
                assert len(clocks) == 10 and levels[:8] == bits(0xa0, True)
                assert all(y-x >= minimum
                           for x,y in zip(clocks[:7],clocks[1:8]))


def pulses():
    # The first high is seen by IF at t=1. WIDTH starts counting at t=2.
    for a in range(4, 12):
        for b in range(7, 14):
            for c in range(10, 17):
                ok = 5 <= a-1 <= 9 and 8 <= b-1 <= 12 and 11 <= c-1 <= 15
                line = [0]+[1]*a+[0]*b+[1]*c+[0]*25
                rows = run("pulse_lock", None, lambda t: line[t],
                           trace="Pulse accepted" if ok else "Pulse refused")
                assert (core.fault == 0) == ok, (a,b,c,rows)
                assert sum(r[2] == 2 for r in rows) == 16*ok


def stress():
    rng = random.Random(0x52a17)
    install(assemble("gate auto zzz1\nforever: jump forever"))
    for _ in range(65537):
        tick()
    assert core.fault == 2 and core.oe == 0
    install(fw["uart_tx"], [45, 1])
    tick()
    install(fw["edge_capture"], fresh=False)
    assert core.epoch == 1 and core.pending
    for _ in range(3000):
        tick()
    assert core.epoch == 2 and len(core.rx) == 4
    for image in list(fw.values()) + [assemble("gate auto zzzz\nload 19\nend")]:
        install(image)
        for _ in range(3500):
            cmd = rng.choice([None]*12 + [5, 6, 9])
            tick(rng.randrange(16), cmd, rng.randrange(256))
    assert covered == set(range(16)), set(range(16)) - covered


def peripherals():
    def read_peer(t):
        nonlocal previous, edges
        scl = not (core.oe & 2)
        if scl and not previous:
            edges += 1
        previous = scl
        level = not (core.oe & 1)
        if scl and edges == 9:
            level = False
        if scl and 10 <= edges <= 17:
            level = bits(0xb6, True)[edges-10]
        return int(level) + 2*scl

    previous, edges = True, 0
    run("i2c_read", 0xa1, read_peer, 6000, "I2C single read")
    assert core.fault == 0 and edges == 19 and list(core.rx) == [0x1b6]
    previous, edges = True, 0
    run("i2c_read", 0xa1, lambda t: 3 & ~core.oe)
    assert core.fault == 4 and not core.rx and core.oe == 0

    def spi_controller(t):
        if t < 12 or t >= 12+8*40:
            return 8
        idx, phase = divmod(t-12, 40)
        return bits(0x53, True)[idx] | ((phase >= 20) << 1)

    rows = run("spi_target", 0x6a, spi_controller, trace="SPI target")
    assert list(core.rx) == [0x153]
    assert [(rows[t][2] >> 2) & 1 for t in range(32,332,40)] == bits(0x6a, True)
    assert not core.oe

    rows = run("usb_ls_ack", 0, lambda t: 0, trace="USB LS ACK at 24 MHz")
    wire = [r[2] for r in rows[1:305]]
    symbols = wire[::16]
    assert all(wire[i] == symbols[i//16] for i in range(304))
    assert symbols[-3:] == [0,0,1]
    assert set(symbols[:-3]) == {1,2}
    decoded = [int(x == y) for x,y in zip([1]+symbols, symbols)]
    assert decoded[:16] == bits(0x80) + bits(0xd2)
    assert not core.oe

    rows = run("onewire_reset", 0, lambda t: 0 if 12600 <= t <= 14500 else 1, 25000)
    assert sum(r[3] & 1 for r in rows) == 12000
    assert list(core.rx) == [0x100]
    rows = run("onewire_write", 0xa3, lambda t: 1, 16000)
    assert sum(r[3] & 1 for r in rows) == 4*1500 + 4*150

    for byte in (0x00,0x96,0xff):
        frame = [0] + bits(byte) + [1]
        rows = run("uart_ack", None, lambda t: frame[min(t//217,9)])
        assert list(core.rx) == [0x100 + byte]
        assert [(r[2] >> 1) & 1 for r in rows[-2171:-1:217]] == [0]+bits(6)+[1]
        rows = run("ps2_rx", None,
                   lambda t: ([0]+bits(byte)+[1,1])[min(t//320,10)] + 2*(t%320 >= 160))
        assert list(core.rx) == [0x100+byte]
        rows = run("swd_shift", byte, lambda t: 0)
        assert [r[2] & 1 for r in rows if r[2] & 2][::12] == bits(byte)
        rows = run("jtag_shift", byte, lambda t: 4)
        assert list(core.rx) == [0x1ff]
        assert [r[2] & 1 for r in rows if r[2] & 2][::12] == bits(byte)
        rows = run("ws2812", byte, lambda t: 0)
        assert [sum(r[2] & 1 for r in rows[i:i+31]) for i in range(2,250,31)] == [
            18 if bit else 9 for bit in bits(byte, True)]
        rows = run("manchester", byte, lambda t: 0)
        assert [rows[i][2] & 1 for i in range(28,402,50)] == bits(byte, True)


def target():
    # Data changes on falling edges. The controller releases SDA for
    # each ACK. Only the device can pull it low during those high phases.
    for half in (54, 200):
        for case in ("write", "foreign", "read", "missing_stop", "bad_stop"):
            address = {"foreign": 0xa2, "read": 0xa1}.get(case, 0xa0)
            data = bits(address, True) + [1] + bits(0x36, True) + [1]
            bus = [3]*20 + [2]*half
            for bit in data:
                bus += [bit]*half + [bit+2]*half
            bus += [0]*half + [2]*half
            bus += [{"missing_stop": 2, "bad_stop": 1}.get(case, 3)]*600
            ack = []

            def peer(t):
                assert not (core.drive & 3) and not (core.oe & 2)
                slot, phase = divmod(t-20-half, half*2)
                if slot in (8, 17) and phase == half:
                    ack.append(core.oe & 1)
                return bus[t] & ~core.oe

            run("i2c_target", 0xa0, peer, len(bus), f"Target {case} half={half}")
            if case == "write":
                assert ack == [1, 1] and list(core.rx) == [0x136]
            else:
                assert not core.oe and not core.rx
                assert core.fault == (3 if case == "missing_stop" else 4)
                assert ack == ([] if case in ("foreign", "read") else [1, 1])


def native_uart():
    for value in (0, 1, 0x55, 0x96, 0xff):
        wire = [0] + bits(value) + [1]
        rows = run("uart40_tx", value, lambda t: 0, trace="UART 40 MHz")
        assert [row[2] for row in rows[2:-1]] == [v for v in wire for _ in range(347)]
        for period in (340, 347, 354):
            for stop in (0, 1):
                install(fw["uart40_rx"])
                for level in wire[:-1] + [stop]:
                    for _ in range(period):
                        tick(level)
                assert (core.fault, list(core.rx)) == ((0, [256+value]) if stop else (4, []))


def processors():
    # A read must leave the preceding SPI write intact. Never use TX.
    install(fw["spi_register"])
    previous = 0
    for command in (0x12, 0x80, 0xbe, 0x73, 0x80):
        seen = []
        for t in range(360):
            if 12 <= t < 332:
                i, phase = divmod(t-12, 40)
                tick(bits(command, True)[i] + 2*(phase >= 20))
                if phase == 20:
                    assert core.oe == 4
                    seen.append(core.drive >> 2)
            else:
                tick(8)
        assert seen == bits(previous, True)
        assert not core.oe and list(core.rx) == [256+command]
        if command < 128:
            previous = command
        assert core.saved == previous
        tick(8, 6)

    install(fw["smbus_pec"])
    check = 0
    for byte in b"123456789" + bytes(range(256)):
        tick(cmd=5, data=byte)
        for _ in range(21):
            tick()
        check ^= byte
        for _ in range(8):
            check = (check << 1) ^ (0x107 if check >= 128 else 0)
        assert core.saved == check and list(core.rx) == [256 + check]
        tick(cmd=6)

    for b in (0, 0x3f, 0x86, 0xff):
        wire = [0] + bits(b) + [1]
        rows = run("uart_transform", None, lambda t: wire[min(9, t//347)], 7200)
        y = (b & 127) + 1
        assert [r[2] >> 1 for r in rows[-3471:-1:347]] == [0] + bits(y ^ 165) + [1]
        assert list(core.rx) == [256 + y]
        for name, offset in (("dmx_slot", 2), ("dmx_start", 4481)):
            rows = run(name, b, lambda t: 0, 6500)
            if name == "dmx_start":
                assert [r[2] for r in rows[1:offset]] == [0]*4000 + [1]*480
            assert [r[2] for r in rows[offset:-1]] == [
                d for d in wire+[1] for _ in range(160)]
        rows = run("apa102_pixel", b, lambda t: core.drive)
        assert [r[2] & 1 for r, prev in zip(rows[1:], rows)
                if r[2] & 2 and not prev[2] & 2] == [1]*8 + bits(b, True)*3
        run("quad_read", b, lambda t: {8: b >> 4, 24: b & 15}.get(t, 0))
        assert list(core.rx) == [256+b]
        rows = run("lin_pid", b, lambda t: 0, 14000)
        ident = b & 63
        p0 = (ident & 0x17).bit_count() % 2
        p1 = 1 - (ident & 0x3a).bit_count() % 2
        result = ident + 64*p0 + 128*p1
        assert list(core.rx) == [256+result]
        assert [r[2] for r in rows[-13021:-1:1302]] == [0]+bits(result)+[1]


# The SPI loader admits raw images too. Exercise a truncated SEAL, a
# thirty-third word, a bad publish and an unarmed write without the DSL.
tick(reset=True)
tick(cmd=2)
tick(cmd=1)
tick(cmd=3)
for _ in range(32):
    tick(cmd=2)
tick(cmd=2)
tick(cmd=3)
tick()
assert core.running
install(Image(0, (0, 0xb000) + (0,) * 30))
tick()
tick()
assert core.fault == 6
processors()
def endpoints():
    from endpoint import compile_endpoint
    spec = json.loads(Path("examples/counter.json").read_text())
    for transport in ("spi", "uart"):
        name = "counter_" + transport
        assert compile_endpoint(spec, transport) == Path("firmware", name+".rv").read_text()
        install(fw[name])
        value = 0
        sequence = [0x85, 0x00, 0x00, 0xff, 0x02, 0x81]
        if transport == "spi":
            sequence += list(range(256)) + [0]*129
        for command in sequence:
            value = (command & 127) if command & 128 else (value + 1) % 256
            if transport == "spi":
                for _ in range(12):
                    tick(8)
                readback = []
                for i, data in enumerate(bits(command, True) + [0]*8):
                    for _ in range(24):
                        tick(data)
                    if i >= 8:
                        assert core.oe == 4
                        readback.append(core.drive >> 2)
                    for _ in range(24):
                        tick(2+data)
                for _ in range(12):
                    tick(0)
                for _ in range(12):
                    tick(8)
                assert readback == bits(value, True) and not core.oe
            else:
                output = []
                for b in [1, 0] + bits(command) + [1]*12:
                    for _ in range(347):
                        output.append(tick(b) >> 1 & 1)
                start = output.index(0)
                assert 11*347 <= start <= 11*347+16
                assert output[start:start+3470] == [
                    x for x in [0]+bits(value)+[1] for _ in range(347)]
            assert core.saved == value and not core.fault and not core.rx

    # The assembler is the final size and control flow check.
    for invalid in [{}, dict(spec, bit=8), dict(spec, one={"from": "x"}),
                    dict(spec, zero={"from": "request", "mask": -1})]:
        try:
            compile_endpoint(invalid, "uart")
        except ValueError:
            continue
        raise AssertionError(invalid)


endpoints()
target()
native_uart()
serial()
peripherals()
i2c()
pulses()
stress()
for value in range(256):
    rows = run("spi0_write",value,lambda t: 0)
    assert not core.rx and not core.fault and core.duration==210
    edges = [b[2]&1 for a,b in zip(rows,rows[1:]) if b[2]&2 and not a[2]&2]
    assert edges == bits(value,True)
stream.close()
Path("build/spans.json").write_text(json.dumps(spans))
Path("build/traces.json").write_text(json.dumps(traces, separators=(",", ":")))
print(f"{len(fw)} images, {len(covered)} opcode classes, {len(traces)} peer traces")
