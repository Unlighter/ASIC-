"""Decode samples dumped by Icarus using the stock libsigrokdecode plugins."""
import json
from pathlib import Path
import re
import subprocess

out = Path("build/decoded")
out.mkdir(exist_ok=True)
report = {}
spi = "spi:clk=1:mosi=0"
uart = "uart:rx=0:baudrate="


def decode(key, data, hz, decoder, annotation=None):
    raw = out / (key+".raw")
    raw.write_bytes(data)
    command = ["sigrok-cli", "-i", str(raw), "-I", f"binary:numchannels=8:samplerate={hz}", "-P", decoder]
    if annotation:
        command += ["-A", annotation]
    proc = subprocess.run(command, check=True, capture_output=True, text=True, timeout=30)
    assert "Traceback" not in proc.stderr, proc.stderr
    (out/(key+".txt")).write_text(proc.stdout)
    rows = [line.partition(": ")[2] for line in proc.stdout.splitlines()]
    assert rows, (key, proc.stderr)
    report[key] = dict(hz=hz, decoder=decoder, annotation=annotation, samples=len(data))
    return rows


def frame(raw):
    # Hold the observed idle levels for decoder startup and end-of-stream flush.
    return raw[:1]*10000 + raw + raw[-1:]*200000


def serial(key, raw, freq, decoder, expected):
    field = "spi=mosi-data" if decoder.startswith("spi") else "uart=rx-data"
    actual = decode(key, raw, freq, decoder, field)
    assert actual == expected.split(), (key,actual,expected)
    report[key]["bytes"] = expected


# One clean transaction per selected interval. Every bit between the
# two bounds is a real lane output, including idle, setup and hold.
samples = Path("build/lane-samples.raw").read_bytes()
spans = json.loads(Path("build/spans.json").read_text())
assert len(spans) == 30
for lane, byte, start, end in spans:
    raw = samples[start:end]
    assert len(raw) == end-start
    if lane.startswith("spi"):
        p, h = divmod(int(lane[-1]), 2)
        decoder = spi + f":cs=3:cpol={p}:cpha={h}"
    else:
        decoder = uart+"115200"
    hz = 25000000 if lane == "uart_tx" else 40000000
    serial(f"{lane}-{byte:02X}",raw + raw[-1:]*500,hz,decoder,f"{byte:02X}")


# Keep all responses in order, even during retries. Model the pull-up
# while the USB transmitter is disabled and exclude stimulus from the host.
parts = re.split(r"(?:reset\n)+", Path("build/pins.txt").read_text())
runs = [[int(w,16) for w in part.split()] for part in parts if part.strip()]
assert len(runs) == 10
tx = bytes(x>>17 & 3 if x & (1<<19) else 1 for x in runs[7])
rows = decode("hid",tx,24000000,"usb_signalling:dp=1:dm=0:signalling=low-speed,usb_packet")
responses = [s for s in rows if re.match(r"^(?:DATA[01] \[|ACK$|STALL$|NAK$)",s)]
assert responses == Path("test/usb-replies.txt").read_text().splitlines()
assert sum(s.startswith("PID:") for s in rows) == len(responses) == 40
report["hid"]["packets"] = responses
burst = Path("build/usb-fs.raw").read_bytes()
fs = decode("usb-fs",bytes(v&3 if v&4 else 2 for v in burst),36000000,
            "usb_signalling:dp=1:dm=0:signalling=full-speed,usb_packet")
assert "DATA0 [ FF ]" in fs and "CRC16: 0xFF00" in fs
report["usb-fs"]["packets"] = ["DATA0 [ FF ]"]

serial("threshold", Path("build/sustained.raw").read_bytes(),40000000,spi+":cs=3",
       " ".join(f"{x:02X}" for x in range(192,212)))
serial("bridge-rx",bytes(x>>24&1 for x in runs[9]),40000000,uart+"115200","31 12 23 03 81 83 70 42 32")
serial("bridge-tx",bytes(x>>12&15 for x in runs[9]),40000000,spi+":cs=3","43 B2")
i2c = "i2c:scl=1:sda=0"
rows = decode("loop",bytes(x>>35&3 for x in runs[6] if x>>39),40000000,i2c)
transaction = [s for s in rows if len(s)>1]
assert transaction == ["Start","Write","Address write: 50","ACK","Data write: 36","ACK","Stop"]
report["loop"]["transaction"] = transaction

# The order and lengths below only locate samples. Line traces come from the RTL dump.
# Peer inputs are identified separately below. The first clock is reset and the second fetch.
records = json.loads(Path("build/cases.js").read_text().split(" = ",1)[1][:-2])
lines = json.loads(Path("profiles/lines.json").read_text())
samples = Path("build/router-samples.raw").read_bytes()
cursor = 0
traces, wire = {}, {}
for key, example in sorted(records.items()):
    end = cursor+1+example["ticks"]
    wire[key] = samples[cursor+1:end]
    if key in lines:
        traces[key] = frame(samples[cursor+3:end])
    cursor = end
assert cursor == len(samples)


def check(name, decoder, *fields):
    # The PS/2 decoder emits a word at the first edge of the next frame.
    raw = traces[name] * (2 if name=="ps2_device" else 1)
    rows = decode(name,raw,lines[name]["hz"],decoder)
    for field in fields:
        assert field in rows,(name,field,rows[-15:])
    report[name]["annotations"] = fields
    return rows


check("adns_write",spi+":cs=2,adns5020","Mouse_Control: 0x0")
check("rgb_spi",spi+",rgb_led_spi","#3a7fca")
check("sd_cmd",spi+":cs=2,sdcard_spi","Command: CMD0 (GO_IDLE_STATE)",
      "Argument: 0x0000","CRC7: 0x4a","End bit: 1")
check("st7735_cmd","st7735:cs=2:clk=1:mosi=0:dc=3","29")
check("tlc5620","tlc5620:clk=1:data=0:load=2:ldac=3","DAC select: DACC",
      "Gain: x1","DAC value: 128","Setting DACC voltage to 1.65V")
steps = check("step_burst","stepper_motor:step=0:dir=1","1000 steps/s","4 steps")
assert [x for x in steps if x.endswith(" steps")] == [f"{i} steps" for i in (1,2,3,4,3,2,1)]
check("cec_poll","cec:cec=0","0x44","EOM=Y","NACK","HDR: Playback_1, Playback_1 | OPC: PING | R: NACK")
check("rc6_mode0","ir_rc6:ir=0:polarity=active-high","Field: 0","Toggle: 0","Address: 12","Data: 35")
check("max7219",spi+":cs=2,max7219","Decode: 0b11111110")
check("dali","dali:dali=0","Raw data: 03","Raw data: 91","Short address: 1")
check("necir","ir_nec:ir=0:polarity=active-high","Address: 0x12","Address#: 0xED",
      "Command: 0x34","Command#: 0xCB")
check("rc5","ir_rc5:ir=0:polarity=active-high","Togglebit: 1",
      "Address: 3 (Extension to TV1 and TV2)","Command: 33 (Program down)")
check("wiegand26","wiegand:d0=0:d1=1","26 bits 00001001000110100010101100")
check("microwire_write","microwire:cs=2:sk=1:si=0:so=3,eeprom93xx:addresssize=6",
      "Write word","Address: 0x000c","Data: 0x7351")
check("ws2812_pixel","rgb_led_ws281x:din=0","#01fe80")
check("ps2_device","ps2:clk=1:data=0","Data: a5","Parity OK","Stop bit")
bits = check("onewire_write","onewire_link:owr=0","Bit: 0","Bit: 1")
assert [b for b in bits if b.startswith("Bit:")] == ["Bit: "+v for v in "00110011"]
for key, data in [("apa102_word","F6 FF 80 01"), ("p9813_word","C7 FF 80 00"),
                  ("mcp4921","3A BC"), ("hc595","A1")]:
    serial(key,traces[key],lines[key]["hz"],spi,data)
for key, fmt, data in [("midi_wire","31250","90 3C 7F"),("rs485","38400","55"),
                       ("dmx_slot","250000:stop_bits=2.0","AB")]:
    serial(key,traces[key],lines[key]["hz"],uart+fmt,data)
for key, fmt, data in [("lin_header","19200","55 92"),("dmx_start","250000:stop_bits=2.0","00"),
                       ("sdi12","1200:parity=even:data_bits=7:invert_rx=yes","30")]:
    rows = check(key,uart+fmt,"Break condition")
    payload = rows[rows.index("Break condition")+1:]
    assert [s for s in payload if re.fullmatch("[0-9A-F]{2}",s)] == data.split()
    assert not any("error" in s.lower() for s in payload)
    report[key]["bytes_after_break"] = data

# Stack the protocol decoders on top of the wire decoders. A subsequent
# BREAK closes the preceding LIN packet in libsigrokdecode 0.5.3.
def fields(key, raw, hz, decoder, expected, origin="Relay output"):
    rows = decode(key,raw,hz,decoder)
    remaining = iter(rows)
    for value in expected:
        assert value in remaining,(key,value,rows[-10:])
    report[key].update(annotations=expected,source=origin)
    return rows


serial("uart9",wire["uart9"][2:],40000000,"uart:rx=0:baudrate=115200:data_bits=9","1A5 03D")
fields("mdio_write",wire["mdio_write"][2:],40000000,"mdio:mdio=0:mdc=1",
       ["WRITE: ABCD PHYAD: 01 REGAD: 01","WRITE: 7351 PHYAD: 01 REGAD: 02"])
fields("modbus_request",wire["modbus_request"][2:],38400000,
       "uart:tx=0:baudrate=38400:stop_bits=2.0,modbus",
       [s for address in ("0x2A / 30043","0x80FF / 63024") for s in
        ("Slave ID: 1","Function 3: Read Holding Registers","Start at address "+address,
         "Read 1 units of data","CRC correct")])
fields("lin_master",wire["lin_master"][2:],19200000,"uart:rx=0:baudrate=19200,lin",
       ["ID: 12 Parity: 2 (ok)","Data: 0x12","Data: 0x34","Checksum: 0x27",
        "ID: 12 Parity: 2 (ok)","Data: 0xFF","Data: 0xFF","Checksum: 0x6D"])
dmx = fields("dmx_universe",wire["dmx_universe"][2:10302],10000000,"dmx512:dmx=0",
             ["Break","MAB","Start code","0 / 0x0","Channel 1","1 / 0x1",
              "Channel 2","42 / 0x2a","Channel 3","128 / 0x80","Channel 4","255 / 0xff"])
assert not any("Invalid" in line for line in dmx)
pulse = wire["dshot300"]
# Measure the last period against a repeat of the same 16-symbol frame.
begin = pulse.index(1)
pwm = decode("dshot-duty",pulse[:begin]+pulse[begin:begin+1280]*2,24000000,"pwm:data=0")
widths = [v for v in pwm if v.endswith("%")][:16]
assert widths==[("37.500000%","75.000000%")[int(bit)] for bit in f"{0x2828:016b}"]
report["dshot-duty"]["duty"] = widths

# Include peer input signals for receivers. The DUT consumes, but does
# not originate, the sensor response, the CAN frame or the JTAG TDO.
def peer(key):
    sample = records[key]
    transitions = sample["probe"]
    return bytes(v for (t,v),(u,_) in zip(transitions,transitions[1:]+[[sample["ticks"],0]])
                 for _ in range(u-t))


fields("jtag_id",bytes(q|(p&1)<<2 for p,q in zip(peer("jtag_id"),wire["jtag_id"],strict=True)),
       40000000,"jtag:tck=0:tms=1:tdo=2:tdi=3",
       ["DR TDO: 01001011101000000000010001110111 (0x4ba00477), 32 bits","UPDATE-DR"],
       "RTL TCK and TMS, peer TDO")
fields("can_monitor",peer("can_monitor"),40000000,"can:can_rx=1:nominal_bitrate=250000",
       ["Identifier: 0 (0x0)","Data byte 0: 0x00","CRC-15 sequence: 0x4426",
        "ACK slot: ACK","End of frame"],"Peer input only")
fields("dht22",peer("dht22"),4000000,"am230x:sda=0",
       ["Humidity: 54.7 %","Temperature: 23.1 °C","Checksum: OK"],"Peer input only")
fields("i2s",peer("i2s"),40000000,"i2s:sck=0:ws=1:sd=2",
       ["Left channel: 0000ca53","Right channel: 000017ef"],"Peer input only")
fields("register-bus",peer("i2c_register"),40000000,i2c,
       ["Address write: 50","ACK","Data write: 37","ACK","Start repeat",
        "Address read: 50","ACK","Data read: AC","NACK","Stop"],"Resolved peer input")

fields("midi-note",traces["midi_wire"],10000000,uart+"31250,midi",
       ["Channel 1: note on (note = 60 'C4', velocity = 127)"])
fields("eeprom-byte",peer("i2c_register"),40000000,i2c+",eeprom24xx",
       ["Word address byte: 37","Random access read (addr=37, 1 byte): AC"],"Resolved peer input")

assert set(lines)-set(report) == {"dshot300","sk6812_rgbw","sirc12"}
(out/"results.json").write_text(json.dumps(report,indent=2)+"\n")
print(len(report),"decoder checks passed")
