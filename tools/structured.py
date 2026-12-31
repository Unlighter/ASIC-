# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Compiler for structured byte-stream programs.

"""Compile structured byte programs to Relay assembly without running user code."""
import argparse
import ast
from pathlib import Path

from relay import SOURCES, assemble

OPS = {ast.Add:"add", ast.Sub:"sub", ast.BitAnd:"and", ast.BitOr:"or", ast.BitXor:"xor",
       ast.Eq:"eq", ast.Lt:"lt"}
UNARY = ("swap", "rol", "ror", "reverse")


def literal(node, low=0, high=255):
    if isinstance(node,ast.Constant) and type(node.value) is int and low <= node.value <= high:
        return node.value
    raise ValueError(f"line {node.lineno}: expected a literal from {low} to {high}")


class Compiler:
    sources = SOURCES
    actions = ()

    def __init__(self, module):
        # Allocate permanent variables first. Temps grow from the opposite end.
        names = sorted({n.id for n in ast.walk(module) if isinstance(n,ast.Name) and
                        isinstance(n.ctx,ast.Store)})
        if len(names)>8:
            raise ValueError("more than eight variables")
        self.variable = {v:f"r{i}" for i,v in enumerate(names)}
        self.lines = ["# "+", ".join(f"{k} = {v}" for k,v in self.variable.items())]
        self.serial = 0
        self.block(module.body)
        # Falling off a source file must not wrap around address 63.
        if self.lines[-1].endswith(":") or not self.lines[-1].startswith(("jump ","halt")):
            self.emit("halt")

    def emit(self,*args):
        self.lines.append(" ".join(map(str,args)))

    def label(self):
        self.serial += 1
        return "L"+str(self.serial)

    def temp(self, depth, node):
        if 7-depth < len(self.variable):
            raise ValueError(f"line {node.lineno}: register pressure exceeds eight bytes")
        return "r"+str(7-depth)

    def operand(self,node,depth):
        if isinstance(node,ast.Name) and node.id in self.variable:
            return self.variable[node.id]
        reg = self.temp(depth,node)
        self.expr(node,reg,depth+1)
        return reg

    def binary(self, dst, op, right, depth):
        if type(op) in (ast.LShift, ast.RShift):
            for _ in range(literal(right,0,7)):
                self.emit("shl" if isinstance(op,ast.LShift) else "shr",dst)
            return
        inst = OPS.get(type(op))
        if not inst:
            raise ValueError(f"line {right.lineno}: unsupported operator")
        if isinstance(right,ast.Constant) and inst in ("add","sub","and","xor"):
            value = literal(right)
            if inst == "sub":
                value, inst = (-value)&255,"add"
            self.emit(inst+"i",dst,value)
        else:
            self.emit(inst,dst,self.operand(right,depth))

    def expr(self, node, dst, depth=0):
        match node:
            case ast.Name(id=name) if name in self.variable:
                src = self.variable[name]
                if src!=dst:
                    self.emit("mov",dst,src)
            case ast.Constant():
                self.emit("li",dst,literal(node))
            case ast.UnaryOp(op=ast.Invert(),operand=arg):
                self.expr(arg,dst,depth)
                self.emit("not",dst)
            case ast.Call(func=ast.Name(id=fn),args=args,keywords=[]):
                if not args and fn in ("recv_a","recv_b"):
                    self.emit("recv",dst,fn[-1])
                elif not args and fn in self.sources:
                    self.emit("read",dst,fn)
                elif len(args)==1 and fn in UNARY:
                    self.expr(args[0],dst,depth)
                    self.emit(fn,dst)
                elif len(args)==2 and fn=="fold":
                    self.expr(args[0],dst,depth)
                    self.emit(fn,dst,self.operand(args[1],depth))
                else:
                    raise ValueError(f"line {node.lineno}: invalid intrinsic {fn}")
            case ast.BinOp(left=a,op=op,right=b) | ast.Compare(left=a,ops=[op],comparators=[b]):
                self.expr(a,dst,depth)
                self.binary(dst,op,b,depth)
            case _:
                raise ValueError(f"line {node.lineno}: invalid byte expression")

    def block(self, body, loop=None):
        for node in body:
            match node:
                case ast.Assign(targets=[ast.Name(id=name)],value=value):
                    dst = self.variable[name]
                    # A nested RHS may still need the old value after the first operation.
                    if any(isinstance(x,ast.Name) and x.id==name for x in ast.walk(value)):
                        self.emit("mov",dst,self.operand(value,0))
                    else:
                        self.expr(value,dst)
                case ast.AugAssign(target=ast.Name(id=name),op=op,value=rhs):
                    self.binary(self.variable[name],op,rhs,0)
                case ast.If(test=test,body=yes,orelse=no):
                    other,done = self.label(),self.label()
                    self.emit("jz",self.operand(test,0),other)
                    self.block(yes,loop)
                    if no:
                        self.emit("jump",done)
                    self.emit(other+":")
                    if no:
                        self.block(no,loop)
                        self.emit(done+":")
                case ast.While(test=test,body=lines,orelse=[]):
                    head,done = self.label(),self.label()
                    self.emit(head+":")
                    infinite = isinstance(test,ast.Constant) and test.value is True
                    if not infinite:
                        self.emit("jz",self.operand(test,0),done)
                    self.block(lines,(head,done))
                    self.emit("jump",head)
                    if not infinite or "jump "+done in self.lines:
                        self.emit(done+":")
                case ast.Continue() | ast.Break() if loop:
                    self.emit("jump",loop[int(isinstance(node,ast.Break))])
                case ast.Expr(value=ast.Call(func=ast.Name(id=fn),args=args,keywords=[])):
                    if fn in self.actions and len(args)==1:
                        self.emit(fn,self.operand(args[0],0))
                    elif fn in ("send_a","send_b") and len(args)==1:
                        self.emit("send",self.operand(args[0],0),fn[-1])
                    elif fn=="drive" and len(args)==2:
                        self.emit("out",self.operand(args[0],0),literal(args[1],0,15))
                    elif fn=="wait" and len(args)==2:
                        self.emit("wait",literal(args[0],0,4),literal(args[1],0,1))
                    elif fn=="delay" and len(args)==1:
                        self.emit("delay",literal(args[0],3,4097))
                    elif fn=="halt" and not args:
                        self.emit("halt")
                    else:
                        raise ValueError(f"line {node.lineno}: invalid action {fn}")
                case _:
                    raise ValueError(f"line {node.lineno}: unsupported statement")


def compile_source(text):
    if len(text)>8192:
        raise ValueError("source exceeds 8192 characters")
    compiler = Compiler(ast.parse(text))
    source = "\n".join(compiler.lines)+"\n"
    assemble(source)
    return source


def programs():
    return {p.stem:compile_source(p.read_text()) for p in sorted(Path("programs").glob("*.rpy"))}


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source",type=Path)
    print(compile_source(cli.parse_args().source.read_text()),end="")
