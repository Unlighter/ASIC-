# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Modbus RTU interoperability over a pseudo-terminal.

"""An unmodified libmodbus RTU client talks to all four simulated stations over a PTY."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from ctypes import CDLL, POINTER, byref, c_char, c_char_p, c_int, c_uint16, c_uint32, c_void_p
import json
import os
from pathlib import Path
import pty
import select

from rig import check, compile_chip, fingerprint, replay, upload
from pipeline import parser, uart_rx, uart_tx


HZ = 768_000
FILE = Path("evidence/modbus.json")


def responder():
    # C receives the register number and returns a computed value. Each
    # byte goes through the reflected 0xa001 division as it enters the FIFO.
    rows = ["idle: fork 5 idle begin", "begin: recv r5 64", "recv r6 64",
            "xori r5 165", "xori r6 90", "delay 1584", "li r0 255", "li r1 255"]
    for i, source in enumerate(("li r3 1", "li r3 3", "li r3 2", "mov r3 r5", "mov r3 r6")):
        rows.extend([source, "send r3 1024", "xor r0 r3", "li r4 8",
                     f"bit{i}: mov r3 r0", "shr r0 r0", f"bit r1 0 carry{i}", f"jump high{i}",
                     f"carry{i}: xori r0 128", f"high{i}: shr r1 r1", f"bit r3 0 tap{i}",
                     f"jump next{i}", f"tap{i}: xori r0 1", "xori r1 160",
                     f"next{i}: djnz r4 bit{i}"])
    rows += ["send r0 1024", "send r1 1024", "jump idle"]
    return "\n".join(rows)+"\n"


def stations():
    reader = uart_rx().replace("expect 0 1", "expect 0 1\ndelay 39\nexpect 0 1")
    monitor = parser((Path(__file__).resolve().parents[1] / "examples/filters/modbus_rtu.rr").read_text())
    monitor = monitor.replace("byte:\nrecv", "byte: fork 5 byte available\navailable: recv")
    tx = uart_tx().replace("delay 39\nmark 0", "delay 79\nmark 0")
    check("available:" in monitor and "delay 79" in tx and reader.count("expect 0 1") == 2,
          "review serial adapters after upstream program changes")
    return [reader, monitor, responder(), tx]


def wire(data):
    # 40 clocks per bit. Unit 1 only. The host uses a separate TX and RX pin.
    return bytes(254 | level for byte in data
                 for level in [0] + [(byte >> k) & 1 for k in range(8)] + [1,1]
                 for _ in range(40))


def read_line(trace):
    result, starts = bytearray(), []
    i = 1
    check(all((w & 255) == 0x40 for w in trace[1:]), "unexpected transmitter enable")
    while i < len(trace):
        if trace[i] & 0x4000:
            i += 1
            continue
        starts.append(i)
        check(i+440 <= len(trace), "partial character")
        bits = [int(bool(trace[i+20+40*k] & 0x4000)) for k in range(11)]
        check(bits[0] == 0 and bits[-2:] == [1,1], "bad RTU framing")
        result.append(sum(v << n for n,v in enumerate(bits[1:9])))
        i += 440
    check(len(starts) == 7 and all(v-u < 1100 for u,v in zip(starts, starts[1:])),
          "unexpected response length or inter-character gap")
    return starts[0], bytes(result)


def stimulus(request):
    # A damaged copy comes first. The client can only see a response to the
    # subsequent intact request. Both requests run in one boot of the chip.
    broken = request[:-1] + bytes([request[-1] ^ 1])
    idle = b"\xff"*1600
    pre = idle + wire(broken) + idle + wire(request)
    return pre + idle*4


def exchange(work, request):
    pins = stimulus(request)
    trace = replay(work, upload(stations()), HZ, pins)
    first, reply = read_line(trace)
    check(first-1-(len(pins)-6400) >= 1540, "early reply to bad CRC or missing 3.5-character silence")
    return reply, dict(request=request.hex(), reply=reply.hex(), clocks=len(trace),
                       silence=first-1-(len(pins)-6400), sha256=fingerprint(trace))


def client(work, address):
    lib = CDLL("libmodbus.so.5", use_errno=True)
    lib.modbus_new_rtu.argtypes = [c_char_p, c_int, c_char, c_int, c_int]
    lib.modbus_new_rtu.restype = c_void_p
    lib.modbus_set_response_timeout.argtypes = [c_void_p, c_uint32, c_uint32]
    lib.modbus_set_slave.argtypes = [c_void_p, c_int]
    lib.modbus_read_registers.argtypes = [c_void_p, c_int, c_int, POINTER(c_uint16)]
    for fn in (lib.modbus_connect, lib.modbus_close, lib.modbus_free):
        fn.argtypes = [c_void_p]
    lib.modbus_close.restype = lib.modbus_free.restype = None
    master, slave = pty.openpty()
    ctx = lib.modbus_new_rtu(os.ttyname(slave).encode(), 19200, b"N", 8, 2)
    try:
        check(ctx and lib.modbus_set_slave(ctx, 1) == 0, "Modbus client creation")
        check(lib.modbus_set_response_timeout(ctx, 120, 0) == 0 and lib.modbus_connect(ctx) == 0,
              "Modbus serial connection")
        word = c_uint16()
        with ThreadPoolExecutor(1) as pool:
            pending = pool.submit(lib.modbus_read_registers, ctx, address, 1, byref(word))
            try:
                request = b""
                while len(request) < 8:
                    check(select.select([master], [], [], 3)[0], "client sent no request")
                    request += os.read(master, 8-len(request))
                reply, record = exchange(work, request)
                check(os.write(master, reply) == len(reply), "short PTY write")
                check(pending.result(timeout=3) == 1 and word.value == (address ^ 0xa55a),
                      "client rejected reply")
                print(f"libmodbus FC03 {address:04x} => {word.value:04x}", record, flush=True)
                return record
            finally:
                if not pending.done():
                    os.close(master)
                    master = None
    finally:
        if ctx:
            lib.modbus_close(ctx)
            lib.modbus_free(ctx)
        if master is not None:
            os.close(master)
        os.close(slave)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--gates", action="store_true")
    options = cli.parse_args()
    work = compile_chip(options.gates)
    if options.gates:
        for row in json.loads(FILE.read_text()):
            _, got = exchange(work, bytes.fromhex(row["request"]))
            check(got == row, "request or pin mismatch against the libmodbus run")
            print("Gate replay", got, flush=True)
    else:
        results = [client(work, address) for address in (0x1234, 0xa55a)]
        if options.write:
            FILE.write_text(json.dumps(results, indent=2)+"\n")
        else:
            check(results == json.loads(FILE.read_text()), "Modbus observations changed")
