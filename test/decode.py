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

# The order and lengths below only locate samples. No model output
# enters the raw files. The first clock is reset and the second fetch.
records = json.loads(Path("build/cases.js").read_text().split(" = ",1)[1][:-2])
lines = json.loads(Path("profiles/lines.json").read_text())
samples = Path("build/router-samples.raw").read_bytes()
cursor = 0
traces = {}
for key, example in sorted(records.items()):
    end = cursor+1+example["ticks"]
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

assert set(lines)-set(report) == {"dshot300","sk6812_rgbw","sirc12"}
(out/"results.json").write_text(json.dumps(report,indent=2)+"\n")
print(len(report),"decoder checks passed")
