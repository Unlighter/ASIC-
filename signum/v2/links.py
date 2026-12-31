# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Flash and symbol-link pin tests.

"""Pin-only peers for the optional SPI flash and the two-bit input."""
import binascii
import random

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge
from asm import assemble
from driver import load
from host import packet
from peers import query, upload, write
from slots import slot
from test import start


def program(levels):
    image = assemble(f"drive {levels}\nmark 1\nloop: jump loop")
    return b"".join(packet(*row) for row in load(0, image)) + packet(0x40, 1)


async def flash(dut, images, status, levels):
    await FallingEdge(dut.clk)
    dut.rst_n.value = 0
    dut.ui_in.value = 5
    await ClockCycles(dut.clk, 12)
    dut.rst_n.value = 1
    for index, data in enumerate(images):
        address = 0
        prev = 0
        bits = 0
        for cycle in range(1024+len(data)*64):
            await FallingEdge(dut.clk)
            assert int(dut.uio_oe.value)==0, "drove pins before slot validation"
            pins = int(dut.uo_out.value)
            if pins & 128:
                if bits:
                    break
                continue
            sck = (pins>>1) & 1
            if sck and not prev:
                if bits<32:
                    address = (address << 1) | ((pins>>2) & 1)
                bits += 1
            if not sck and prev and bits>=32:
                i = bits-32
                bit = (data[i//8] >> (7-i%8)) & 1 if i<len(data)*8 else 0
                dut.ui_in.value = 5 | (bit<<3)
            prev = sck
        else:
            raise AssertionError("no end of flash request")
        assert address == 0x03000000 + index*32768, hex(address)
    dut.ui_in.value = 4
    await ClockCycles(dut.clk, 24)
    assert int(dut.uo_out.value) & 128
    assert int(dut.uio_oe.value)==(3 if levels else 0)
    assert int(dut.uio_out.value)&3 == levels
    assert await query(dut, 0x44)==status


@cocotb.test()
async def autonomous(dut):
    await start(dut, 16668)
    a, b = program("01"), program("10")
    good = slot(2,a)
    backup = slot(2,b)
    await flash(dut, [good], 1, 1)
    corrupt = good[:-1] + bytes([good[-1]^1])
    # The bad CRC is encountered after all writes. Reject an embedded
    # launch even when the enclosing slot has a valid CRC.
    for bad in (corrupt, slot(2,a+a), slot(2,packet(3,1)+a), slot(1,a)):
        await flash(dut, [bad, backup], 3, 2)
    await flash(dut, [corrupt,corrupt], 7, 0)
    assert await query(dut, 5)==0
    await upload(dut, 0, "drive 11\nspin: jump spin")
    await write(dut, 0x40, 1)
    assert int(dut.uio_oe.value)==3


def frame(kind=0x88b5):
    body = bytes.fromhex("020000000001020000000002") + kind.to_bytes(2,"big") + bytes(range(46))
    fcs = binascii.crc32(body).to_bytes(4,"little")
    raw = b"\x55"*7 + b"\xd5" + body + fcs
    return [(byte>>bit)&3 for byte in raw for bit in range(0,8,2)]


async def feed(dut, pairs):
    trace = []
    for t in range(len(pairs)+12):
        await FallingEdge(dut.clk)
        assert int(dut.uio_oe.value) & 192 == 0
        trace.append(int(dut.uo_out.value)>>4 & 1)
        dut.ui_in.value = 132 if t<len(pairs) else 4
        dut.uio_in.value = (pairs[t]<<6) if t<len(pairs) else 0
    return trace[3:3+len(pairs)]


@cocotb.test()
async def ethernet(dut):
    await start(dut, 20000)
    for n in (0,1):
        await upload(dut,n, "loop: fork 2 loop count\ncount: addi r0 1\njump loop")
    await write(dut,0x40,3)
    for op,val in ((0x51,288),(0x52,80),(0x53,0xb588),(0x50,15)):
        await write(dut,op,val)
    assert await query(dut,0x51,128)==0xe050
    expected = frame()
    await feed(dut, expected)
    assert await query(dut,0x55)&63 == 0
    assert await query(dut,0x56) == 0x4120
    assert await query(dut,0x57)==0x20e3
    assert await query(dut,0x58)==0xdebb
    for pairs,reason in ((frame(0x800),8),([0]+expected[1:],1),
                         (expected[:-1],6),(expected+[0],6),
                         (expected[:-1]+[expected[-1]^2],4)):
        await feed(dut, pairs)
        assert await query(dut,0x55)&63 == reason
    assert await query(dut,0x59)==0x501
    assert await query(dut,6)==1
    assert await query(dut,0x16)==5
    rng = random.Random(0x254)
    for position in (0,31,80,87,287,*rng.sample(range(88,287),6)):
        await write(dut,0x50,0)
        await write(dut,0x54,(rng.randrange(1,4)<<14)|position)
        await write(dut,0x50,47)
        await feed(dut,expected)
        assert await query(dut,0x55)&63 == (1 if position<32 else 12 if position<88 else 4)
    assert await query(dut,0x16)==16


@cocotb.test()
async def transducer(dut):
    await start(dut,16668)
    # Watch for 3,2,1. Emit on every complete pattern and reject on
    # 3,2,0. A second 3 can start a new match immediately.
    for state in range(3):
        for symbol in range(4):
            action = 1 if symbol==3 else 2 if state==1 and symbol==2 else 0
            if state==2 and symbol<2:
                action |= 16 if symbol else 32
            await write(dut,0x80+4*state+symbol,action)
    await write(dut,0x50,17)
    assert await query(dut,0x84,63)==0xe050
    assert await feed(dut,[3,2,1,2,3,3,2,1])==[0,0,1,0,0,0,0,1]
    assert await query(dut,0x55)&63 == 0
    assert await feed(dut,[3,2,0,3,2,1])==[0,0,0,0,0,1]
    assert await query(dut,0x55)&63 == 16
    assert await query(dut,0x59)==257


async def exchange(dut, slow):
    from usb_in import firmware
    from test import token, data_packet, nrzi
    clocks = 16 if slow else 4
    idle = 2 if slow else 1
    dut.uio_in.value = idle
    data = None if slow else b"\xff"
    await upload(dut,0,firmware(127,15,data,slow))
    await write(dut,0x40,1)

    def cable(packet, stuff=True):
        wire = nrzi(packet,stuff)[::16//clocks]
        return [3-x if slow and x else x for x in wire]

    async def transaction(wire, reply=None):
        trace = []
        for i in range(len(wire)+clocks*86):
            await FallingEdge(dut.clk)
            dut.uio_in.value = wire[i] if i<len(wire) else idle
            oe = int(dut.uio_oe.value)
            assert oe in (0,3)
            trace.append(int(dut.uio_out.value)&3 if oe else None)
        expected = [None]*len(trace)
        if reply:
            offset = len(wire)+2*clocks+3
            wave = cable(reply)
            expected[offset:offset+len(wave)] = wave
        assert trace==expected, next((i,x,y) for i,(x,y) in enumerate(zip(trace,expected)) if x!=y)

    request = token(0x69,127,15)
    response = b"\x5a" if slow else data_packet(data,False)
    await transaction(cable(token(0x69,127,14)))
    await transaction(cable(request[:2]+bytes([request[2]^128])))
    await transaction(cable(request,False))
    illegal = cable(request)
    illegal[clocks*10:clocks*11] = [3]*clocks
    await transaction(illegal)
    for _ in range(2):
        await transaction(cable(request),response)


@cocotb.test()
async def usb_full(dut):
    await start(dut,20834)
    await exchange(dut,False)


@cocotb.test()
async def usb_low(dut):
    await start(dut,41666)
    await exchange(dut,True)
