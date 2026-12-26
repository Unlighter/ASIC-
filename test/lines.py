"""Independent receiver checks. Expected durations do not come from JSON."""
from pathlib import Path
from frames import pack
from relay import image
from wavecode import library, compile_frame
from router_vectors import Fixture, examples, save_examples
import json

programs = library()
stream = Path("build/lines.txt").open("w")
checked = set()


def wire(name, values, n, idle, duration, leader=0):
    data = pack(name,*values)
    source = programs[name]
    cpu = Fixture(stream,source,a=data)
    Path(f"build/{name}.relay").write_bytes(image(source))
    # Initial idle, one receive per byte, counter setup, optional bit test.
    for _ in range(2*len(data)+5+(0 if leader else 2)):
        cpu.tick()
    trace = bytes(cpu.tick() for _ in range(duration))
    assert cpu.tick()==idle and not cpu.queues[0],name
    assert len(data)==(n+7)//8
    examples[name] = cpu.demo()
    checked.add(name)
    return trace


def waveform(name, values, data, idle, symbols, head=(), tail=()):
    def expand(pairs):
        return b"".join(bytes([v])*t for v,t in pairs)
    target = expand(head)+b"".join(expand(symbols[int(v)]) for v in data)+expand(tail)
    trace = wire(name,values,len(data),idle,len(target),bool(head))
    if trace != target:
        diff = next(i for i,(a,b) in enumerate(zip(trace,target)) if a!=b)
        raise AssertionError((name,diff,trace[diff],target[diff]))


def msb(value,width=8):
    return f"{value:0{width}b}"


def lsb(value,width=8):
    return msb(value,width)[::-1]


def pulse(h0,h1,period):
    return [[(1,t),(0,period-t)] for t in (h0,h1)]


def clock(period,base=0):
    return [[(base+v,period//2),(base+v+2,period//2)] for v in (0,1)]


waveform("dshot300",(321,0),msb(0x2828,16),0,pulse(30,60,80))
waveform("necir",(18,52),lsb(18)+lsb(237)+lsb(52)+lsb(203),0,
         [[(1,562),(0,t)] for t in (563,1688)],[(1,9000),(0,4500)],[(1,562)])
waveform("sirc12",(17,37),lsb(37,7)+lsb(17,5),0,
         [[(1,t),(0,600)] for t in (600,1200)],[(1,2400),(0,600)])
waveform("rc5",(1,3,33),"11100011100001",0,[[(1-v,889),(v,889)] for v in (0,1)])
w = msb(0x123456,24)
waveform("wiegand26",(18,0x3456),"0"+w+"0",3,[[(2,50),(3,1950)],[(1,50),(3,1950)]])
waveform("dali",(3,145),msb(0x0391,16),1,[[(1-v,5000),(v,5000)] for v in (0,1)],
         [(0,5000),(1,5000)])
for name,level in (("dmx_start",0),("dmx_slot",171)):
    wave = [(0,1000),(1,120)] if name=="dmx_start" else []
    waveform(name,(level,),lsb(level),1,[[(0,40)],[(1,40)]],wave+[(0,40)],[(1,80)])
waveform("ws2812_pixel",(1,254,128),msb(0xfe0180,24),0,pulse(14,28,50))
waveform("sk6812_rgbw",(1,254,128,255),msb(0xfe0180ff,32),0,pulse(12,24,50))
waveform("apa102_word",(22,1,128,255),msb(0xf6ff8001,32),0,clock(64))
waveform("p9813_word",(0,128,255),msb(0xc7ff8000,32),0,clock(80))
waveform("max7219",(9,254),msb(0x09fe,16),4,clock(40),[(0,20)],[(0,20),(4,20)])
waveform("mcp4921",(0xabc,),msb(0x3abc,16),12,clock(40,8),[(8,20)],[(8,20),(12,20),(4,20)])
waveform("hc595",(0xa1,),msb(0xa1),0,clock(40),tail=[(0,20),(4,20)])
waveform("microwire_write",(12,0x7351),"101001100"+msb(0x7351,16),0,clock(80,4),
         [(4,40)],[(4,40)])
waveform("ps2_device",(0xa5,),"0"+lsb(0xa5)+"11",3,
         [[(2+v,35),(v,35)] for v in (0,1)],tail=[(3,55)])
waveform("onewire_write",(0xcc,),lsb(0xcc),1,[[(0,t),(1,2800-t)] for t in (2400,240)])
waveform("lin_header",(0x12,),"0"+lsb(85)+"10"+lsb(0x92)+"1",1,
         [[(0,1000)],[(1,1000)]],[(0,14000),(1,2000)])
waveform("midi_wire",(144,60,127),"".join("0"+lsb(x)+"1" for x in (144,60,127)),
         1,[[(0,320)],[(1,320)]])
waveform("rs485",(0x55,),lsb(85),1,[[(2,1000)],[(3,1000)]],[(3,60),(2,1000)],[(3,1000)])
waveform("sdi12",(48,),lsb(48,7)+"0",0,[[(1,1000)],[(0,1000)]],
         [(1,15000),(0,11000),(1,1000)],[(0,1000)])
waveform("cec_poll",(4,),"01000100",1,[[(0,1500),(1,900)],[(0,600),(1,1800)]],
         [(0,3700),(1,800)],[(0,600),(1,1800),(0,600),(1,1800)])
waveform("step_burst",(0xf0,),"11110000",0,
         [[(v,100),(v+1,100),(v,800)] for v in (0,2)])
waveform("tlc5620",(2,0,128),"10010000000",4,
         [[(4+v,20),(6+v,20),(4+v,20)] for v in (0,1)],[(4,40)],[(0,40),(4,40)])
waveform("rgb_spi",(0x3a,0x7f,0xca),msb(0x3a7fca,24),0,clock(80))
waveform("st7735_cmd",(0x29,),"00101001",4,clock(40),[(0,20)],[(0,20),(4,20)])
waveform("adns_write",(0x0d,0),msb(0x8d00,16),4,clock(48),[(0,24)],[(0,24),(4,24)])
assert pack("sd_cmd",8,0x1aa)==bytes.fromhex("48 00 00 01 aa 87")
waveform("sd_cmd",(0,0),msb(0x400000000095,48),5,clock(128),[(1,64)],[(1,64),(5,64)])
waveform("rc6_mode0",(0x12,0x35),msb(0x1235,16),0,
         [[(0,444),(1,444)],[(1,444),(0,444)]],
         [(1,2664),(0,888),(1,444),(0,888),(1,444),(0,444),(1,444),(0,444),
          (1,444),(0,888),(1,888)],[(0,2664)])
assert checked == set(programs)
for invalid in (1, 2, 9):
    test = json.loads(Path("profiles/lines.json").read_text())["dshot300"]
    test["one"][-1][1] = invalid
    try:
        compile_frame(test)
    except ValueError:
        continue
    raise AssertionError("impossible symbol duration accepted")
stream.close()
print(len(checked),"verified line profiles")

save_examples("lines")
