# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Host framing and pin-level exercises.
# Adapted for Signum from the Tiny Tapeout Verilog template.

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


def crc_field(bits, width, polynomial):
    mask = (1 << width) - 1
    reg = mask
    for bit in bits:
        reg = (reg >> 1) ^ (polynomial if (reg ^ bit) & 1 else 0)
    return reg ^ mask


def serial_octets(data):
    return [byte >> i & 1 for byte in data for i in range(8)]


def token(pid, addr, ep=0):
    field = addr + 128*ep
    check = crc_field(serial_octets(field.to_bytes(2, "little"))[:11], 5, 20)
    return bytes([pid]) + (field + check*2048).to_bytes(2, "little")


def data_packet(data=b"", odd=True):
    check = crc_field(serial_octets(data), 16, 0xa001)
    return bytes([0x4b if odd else 0xc3]) + data + check.to_bytes(2, "little")


def nrzi(packet, stuff=True):
    out, state, ones = [], 1, 0
    for bit in serial_octets(b"\x80" + packet):
        if bit:
            ones += 1
        else:
            state ^= 3
            ones = 0
        out.extend([state]*16)
        if ones == 6 and stuff:
            state ^= 3
            ones = 0
            out.extend([state]*16)
    return out + [0]*32 + [1]*16
