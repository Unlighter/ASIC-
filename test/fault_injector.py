"""Replay the emitted pins including delays and a stalled-peer recovery."""
from pathlib import Path
import sys
from struct import unpack

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge

from test import start, send, control

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"tools"))
from relay import image


@cocotb.test()
async def replay(dut):
    await start(dut)
    source = (root/"field/faults.rr").read_text()
    program = unpack(">64H",image(source))
    traces = []
    for attempt in range(2):
        await control(dut,0x30)
        await control(dut,0x20)
        for word in program:
            await send(dut,0x21,word)
        assert await control(dut,0x30,3)==0x5a30
        await FallingEdge(dut.clk)
        trace = []
        async def hold(value, clocks):
            dut.ui_in.value = 4 | value<<3
            for _ in range(clocks):
                await FallingEdge(dut.clk)
                trace.append(int(dut.uo_out.value)>>1&15)

        state = 0x63
        seen = set()
        flips = 0
        latency = set()
        for i in range(255):
            data = (i*13>>3)&1
            # Independent polynomial long division, including x^8.
            state *= 2
            if state>=256:
                state ^= 0x11d
            seen.add(state)
            fault = (state%8)==0
            flips += fault
            start_at = len(trace)
            await hold(1+2*data,98)
            await hold(2*data,62)
            segment = trace[start_at:]
            high = [j for j,v in enumerate(segment) if v&1]
            assert len(high)==8 and high==list(range(high[0],high[0]+8))
            assert all(segment[j]==1+2*(data^fault)+4*fault for j in high)
            latency.add(high[0])
        assert flips==31 and len(seen)==255 and len(latency)>=8
        # Hung-high peer causes a timeout without an extra output edge.
        start_at = len(trace)
        await hold(3,1024)
        assert sum(v&1 for v in trace[start_at:])==8 and trace[-1]==8
        await hold(0,80)
        start_at = len(trace)
        await hold(1,98)
        await hold(0,62)
        assert sum(v&1 for v in trace[start_at:])==8 and trace[-1]<8
        traces.append(trace)
        dut._log.info("cycle %d, 31/255 flips, strobe offsets %s",attempt,sorted(latency))
    assert traces[0]==traces[1]
