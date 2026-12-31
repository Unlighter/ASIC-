# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Fixed-record filter compiler.

"""Compile a fixed-record filter into a loop, independent of record length."""
import argparse
import json
from pathlib import Path
from relay import assemble


def number(x, low=0, high=255):
    if type(x) is not int or not low <= x <= high:
        raise ValueError(f"expected integer {low}..{high}")
    return x


def compile_record(spec):
    keys = {"length","check","field","prefix","suffix","seed","xorout","polynomial",
            "match","output","source","sink"}
    if not isinstance(spec,dict) or spec.keys()-keys:
        raise ValueError("unrecognized record key")
    n = number(spec.get("length"),1)
    field = number(spec.get("field"),0,n-1)
    check = spec.get("check")
    if check not in ("crc8","xor","sum","neg_sum"):
        raise ValueError("select crc8, sum, neg_sum or xor")
    seed = number(spec.get("seed",0))
    invert = number(spec.get("xorout",0))
    if check!="crc8" and "polynomial" in spec:
        raise ValueError("polynomial requires crc8")
    src, dst = spec.get("source","a"), spec.get("sink","b")
    if src not in ("a","b") or dst not in ("a","b"):
        raise ValueError("unknown lane")
    code = [f"# {n} covered bytes, emit field {field} after {check} validation",
            "start: li r6 0"]

    # Never branch out of a bad record early. The next receive must
    # begin at the same alignment even after a mismatched fixed byte.
    def literals(name):
        values = spec.get(name,[])
        if type(values) is not list:
            raise ValueError("literal bytes must be an array")
        for value in values:
            code.extend([f"recv r1 {src}",f"xori r1 {number(value)}","or r6 r1"])

    literals("prefix")
    code.extend([f"li r0 {n}",f"li r2 {seed}"])
    if check=="crc8":
        poly = number(spec.get("polynomial"),1)
        if not poly&1:
            raise ValueError("use a polynomial with a nonzero constant term")
        code.append(f"li r4 {poly}")
    code.extend([f"byte: recv r1 {src}","mov r3 r0",f"xori r3 {n-field}",
                 "jnz r3 update","mov r5 r1","update:"])
    if check=="crc8":
        code.extend(["xor r2 r1","li r3 8","next: fold r2 r4","djnz r3 next"])
    else:
        op = {"xor":"xor","sum":"add","neg_sum":"sub"}[check]
        code.append(f"{op} r2 r1")
    code += ["djnz r0 byte",f"recv r1 {src}", "xor r2 r1",f"xori r2 {invert}","or r6 r2"]
    literals("suffix")
    if "match" in spec:
        match = spec["match"]
        if not isinstance(match,dict) or set(match)!={"mask","value"}:
            raise ValueError("expected a mask and value")
        mask, value = number(match["mask"]), number(match["value"])
        if value & ~mask:
            raise ValueError("inconsistent predicate")
        code += ["mov r3 r5",f"andi r3 {mask}",f"xori r3 {value}","or r6 r3"]
    code.append("jnz r6 start")
    transform = spec.get("output",[])
    if not isinstance(transform,list):
        raise ValueError("output must be an array")
    for step in transform:
        if step=="accumulate":
            code.extend(["add r5 r7","mov r7 r5"])
        elif step=="delta":
            code.extend(["mov r3 r5","sub r5 r7","mov r7 r3"])
        elif isinstance(step,list) and len(step)==2 and step[0] in ("addi","xori","andi"):
            code.append(f"{step[0]} r5 {number(step[1])}")
        else:
            raise ValueError(f"invalid transform {step}")
    if sum(s in ("delta","accumulate") for s in transform)>1:
        raise ValueError("only one history register")
    code.extend([f"send r5 {dst}", "out r5 15", "jump start"])
    source = "\n".join(code)+"\n"
    assemble(source)
    return source


def records():
    specs = json.loads(Path("profiles/records.json").read_text())
    return {key:compile_record(spec) for key,spec in specs.items()}


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("json", type=Path)
    cli.add_argument("key",nargs="?")
    args = cli.parse_args()
    data = json.loads(args.json.read_text())
    print(compile_record(data[args.key] if args.key else data),end="")
