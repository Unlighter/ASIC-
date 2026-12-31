# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Pin peers for the closed-loop serial bridge.

"""Independent pin-level SPI target and open-drain I²C sink."""
import json
from pathlib import Path

import cocotb
from cocotb.triggers import FallingEdge

from peers import upload, query
from serial_bridge import HZ, bridge
from test import send, start

work = Path(__file__).resolve().parents[2]/"build/weave2"
requests = [0x35,0x81,0x0f]
answers = [0xc2,0x55,0x8e]


class Sink:
    def __init__(self, khz):
        self.period = 50000//khz
        self.last = 3
        self.received = []
        self.busy = False
        self.count = self.stretch = 0

    def step(self, t, oe):
        scl, sda = int(not (oe&128)), int(not (oe&64))
        if self.busy:
            # Stretch the first transaction. NACK the second address.
            if not self.received and self.count==3 and scl and self.stretch < 137:
                self.stretch += 1
                scl = 0
            if self.count in (8,17) and len(self.received)!=1:
                sda = 0
        before = self.last
        self.last = (scl<<1)|sda
        if before==3 and self.last==2:
            assert not self.busy
            self.busy, self.count, self.bits = True, 0, []
            self.rising = []
        elif before==2 and self.last==3:
            assert self.busy
            # The final partial clock releases SDA for STOP.
            assert len(self.bits)==self.count+1
            assert self.count==(9 if len(self.received)==1 else 18)
            for i,(a,b) in enumerate(zip(self.rising,self.rising[1:])):
                assert b-a==self.period+(137 if not self.received and i==2 else 0),(i,b-a)
            frame = [sum(self.bits[n+j]<<(7-j) for j in range(8))
                     for n in range(0,self.count,9)]
            self.received.append(frame)
            self.busy = False
        elif self.busy and before&2 and not scl:
            self.count = len(self.bits)
            # Acknowledge while low, including the first low cycle.
            if self.count in (8,17) and len(self.received)!=1:
                self.last &= 2
            elif self.count in (9,18):
                self.last |= int(not (oe&64))
        elif self.busy and not before&2 and scl:
            self.bits.append(sda)
            self.rising.append(t)
        return self.last<<6


async def exchange(dut, mode, khz, baud):
    code = bridge(mode,baud,0x52,khz)
    for i,source in enumerate(code):
        await upload(dut,i,source)
    launch = cocotb.start_soon(send(dut,0x40,15))
    for _ in range(350):
        await FallingEdge(dut.clk)
        if int(dut.uo_out.value)&32:
            break
    else:
        raise AssertionError("launch timeout")

    # A false start and a bad stop must both be discarded.
    gap = max(round(HZ*12/baud),12000 if khz==100 else 4000)
    schedule = {0:1, 20:0, 23:1}
    for k,byte in enumerate([0x00]+requests):
        for j,level in enumerate([0]+[(byte>>i)&1 for i in range(8)]+[int(k!=0),1]):
            schedule[50+gap//10+k*gap+round(HZ*j/baud)] = level
    sink = Sink(khz)
    frames, edges, samples = [], [], []
    cpol, cpha = divmod(mode,2)
    miso = rx = 1
    prev_sck, prev_cs = cpol, 0
    stimulus, outputs = [], []
    for t in range(5*gap+1000):
        uo,oe,val = [int(pin.value) for pin in (dut.uo_out,dut.uio_oe,dut.uio_out)]
        assert oe&val&192==0, "D drove a high level"
        if t>2:
            assert oe&63==44, (t,oe)
        cs,clk = (uo>>2)&1,(val>>3)&1
        if cs and not prev_cs:
            assert clk==cpol and len(frames)<3
            edges, samples = [], []
            if not cpha:
                miso = answers[len(frames)]>>7
        if cs and clk!=prev_sck:
            if edges:
                assert t-edges[-1]==10
            edges.append(t)
            if (clk!=cpol) != bool(cpha):
                samples.append((val>>2)&1)
            elif len(samples)<8:
                miso = (answers[len(frames)]>>(7-len(samples)))&1
        if not cs and prev_cs:
            assert len(edges)==16 and clk==cpol
            frames.append(sum(b<<(7-i) for i,b in enumerate(samples)))
        prev_sck,prev_cs = clk,cs
        rx = schedule.get(t,rx)
        external = rx | (miso<<4) | sink.step(t,oe) | 0x2e
        if t==0 or external!=previous:
            stimulus.append(f"{t} {external:02x} 00")
        previous = external
        dut.uio_in.value = external
        outputs.append((uo<<16)|(val<<8)|oe)
        await FallingEdge(dut.clk)
    await launch
    assert frames==requests,frames
    assert sink.stretch==137
    assert sink.received==[[0xa4,answers[0]],[0xa4],[0xa4,answers[2]]],sink.received
    assert (await query(dut,0x36,5))&255==2
    assert (await query(dut,0x36,6))&255==1
    errors = (await query(dut,0x0a))>>8
    assert errors==2,errors
    tag = f"adapter-{mode}"
    project = dict(title=f"UART to SPI mode {mode} to I²C",hz=HZ,code=code,baud=baud,
                   cycles=min(32768,len(outputs)-1),stim="\n".join(stimulus),
                   note="A discards two framing errors. B sends 35 81 0F. C returns C2 55 8E. D writes C2, handles an address NACK, then writes 8E. Target inputs replay a recorded peer.")
    (work/(tag+".json")).write_text(json.dumps(project,indent=2)+"\n")
    (work/(tag+".txt")).write_text("".join(f"{v:06x}\n" for v in outputs))


@cocotb.test()
@cocotb.parametrize(mode=[0,1,2,3])
async def adapter(dut,mode):
    await start(dut,20000)
    await exchange(dut,mode,100 if mode<2 else 400, (57600,115200,115200,230400)[mode])
