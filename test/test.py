"""Black-box exercises shared by RTL and the Tiny Tapeout gate job."""
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge


def encode(op, arg):
    header = bytes([op, arg >> 8, arg & 255])
    check = 0
    for byte in header:
        check ^= byte
        for _ in range(8):
            check = ((check << 1) ^ (7 if check & 128 else 0)) & 255
    return (int.from_bytes(header, "big") << 8) | check


async def start(dut, period_ps=25000):
    dut.ena.value = 1
    dut.rst_n.value = 0
    dut.ui_in.value = 4
    dut.uio_in.value = 255
    cocotb.start_soon(Clock(dut.clk, period_ps, unit="ps").start())
    await ClockCycles(dut.clk, 12)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 12)


async def send(dut, op, arg=0, flip=0, length=32):
    packet = encode(op, arg) ^ flip
    result = 0
    for i in reversed(range(length)):
        bit = (packet >> i) & 1
        dut.ui_in.value = bit
        await ClockCycles(dut.clk, 5)
        await FallingEdge(dut.clk)
        result = result * 2 + (int(dut.uo_out.value) & 1)
        dut.ui_in.value = 2 | bit
        await ClockCycles(dut.clk, 5)
        await FallingEdge(dut.clk)
    dut.ui_in.value = 0
    await ClockCycles(dut.clk, 5)
    dut.ui_in.value = 4
    await ClockCycles(dut.clk, 6)
    return result >> 16
