# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Differential tests for fixed-record filters.

"""Compare complete compiler products against a direct record predicate."""
import json
from pathlib import Path
from random import Random
from functools import reduce
from operator import xor
from record import compile_record
from relay import image, assemble
from router_vectors import Fixture, examples, save_examples


def check_byte(body, spec):
    initial = spec.get("seed",0)
    if spec["check"]=="crc8":
        # Long division instead of the processor's repeated fold.
        remainder = (int.from_bytes(bytes(body),"big") ^ (initial << (8*len(body)-8))) << 8
        while remainder.bit_length()>8:
            remainder ^= (256+spec["polynomial"]) << (remainder.bit_length()-9)
    elif spec["check"]=="xor":
        remainder = reduce(xor,body,initial)
    else:
        remainder = (initial+sum(body)*(1 if spec["check"]=="sum" else -1))%256
    return remainder ^ spec.get("xorout",0)


def expected(records, spec):
    previous = 0
    output = []
    prefix = spec.get("prefix",[])
    suffix = spec.get("suffix",[])
    end = len(prefix)+spec["length"]
    mask = spec.get("match",{"mask":0,"value":0})
    for record in records:
        body = record[len(prefix):end]
        x = body[spec["field"]]
        if (record[:len(prefix)] != prefix or record[end+1:] != suffix or
            record[end]!=check_byte(body,spec) or x&mask["mask"] != mask["value"]):
            continue
        for op in spec.get("output",[]):
            if op=="accumulate":
                x = previous = (previous+x)%256
            elif op=="delta":
                x,previous = (x-previous)%256,x
            else:
                arg = op[1]
                x = {"addi":(x+arg)%256,"andi":x&arg,"xori":x^arg}[op[0]]
        output.append(x)
    return output


cases = json.loads(Path("profiles/records.json").read_text())
assert check_byte([0xbe,0xef],cases["sht3x"])==0x92
assert check_byte(b"123456789",cases["j1850"])==0x4b
rng = Random(501)
count = 0
with Path("build/records.txt").open("w") as stream:
    for name,spec in cases.items():
        program = compile_record(spec)
        Path(f"build/{name}.relay").write_bytes(image(program))
        records = []
        n = spec["length"]
        for _ in range(2 if n>64 else 25):
            body = list(rng.randbytes(n))
            if "match" in spec:
                m = spec["match"]
                body[spec["field"]] &= ~m["mask"]
                body[spec["field"]] |= m["value"]
            packet = spec.get("prefix",[])+body+[check_byte(body,spec)]+spec.get("suffix",[])
            records.append(packet)
            bad = packet.copy()
            bad[rng.randrange(len(bad))] ^= 1 << rng.randrange(8)
            records.append(bad)
            if "match" in spec:
                body[spec["field"]] ^= m["mask"]
                records.append(spec.get("prefix",[])+body+[check_byte(body,spec)]+spec.get("suffix",[]))
        count += len(records)
        data = sum(records,[])
        source = int(spec.get("source","a")=="b")
        sink = int(spec.get("sink","b")=="b")
        peer = Fixture(stream,program,**{"ab"[source]:data})
        for i in range(len(data)*160):
            peer.tick(host=i%11==0,full=i%7<3)
            if not peer.queues[source] and peer.cpu.request() and peer.cpu.request()[:2]==(source,False):
                break
        else:
            raise AssertionError(name)
        good = expected(records,spec)
        assert good and peer.tx[sink]==good and not peer.tx[1-sink],name
        preview = sum(records[:(3 if "match" in spec else 2)],[])
        sample = Fixture(stream,program,**{"ab"[source]:preview})
        for i in range(len(preview)*160):
            sample.tick(pins=255)
            if not sample.queues[source] and sample.cpu.request() and sample.cpu.request()[:2]==(source,False):
                break
        assert sample.tx[sink]==good[:1]
        examples[name] = sample.demo()
        print(name,len(assemble(program)),"words",len(records),"records",len(good),"accepted")
for wrong in ({"length":256},{"length":False},{"field":2},{"polynomial":6},{"output":["bad"]},
              {"prefix":[0]*64},{"match":{"mask":7,"value":8}},{"source":"c"}):
    try:
        compile_record({**cases["sht3x"],**wrong})
    except ValueError:
        continue
    raise AssertionError(wrong)
print(count,"records compared")

save_examples("records")
