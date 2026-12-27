"""Compile a clocked 1..32 bit CRC comparator to a release Relay image."""
import argparse
from dataclasses import dataclass
from pathlib import Path

from relay import assemble, image


@dataclass(frozen=True)
class CRC:
    width: int
    poly: int
    initial: int
    reflected: bool
    xorout: int
    check: int

    def __post_init__(self):
        params = self.poly,self.initial,self.xorout,self.check
        if not 1<=self.width<=32 or not self.poly or any(
                type(v)!=int or not 0<=v<1<<self.width for v in params):
            raise ValueError("CRC parameters do not fit the selected width")

    def raw(self, digest):
        if not 0<=digest<1<<self.width:
            raise ValueError("invalid comparison value")
        x = digest ^ self.xorout
        if self.reflected:
            x = int(f"{x:0{self.width}b}"[::-1],2)
        return x

    def bits(self, data):
        order = range(8) if self.reflected else range(7,-1,-1)
        return [x>>i&1 for x in data for i in order]


# Published check values for the nine ASCII characters 123456789.
PROFILES = {
    "usb5": CRC(5,5,31,True,31,0x19),
    "mmc7": CRC(7,9,0,False,0,0x75),
    "maxim8": CRC(8,0x31,0,True,0,0xa1),
    "can15": CRC(15,0x4599,0,False,0,0x059e),
    "arc16": CRC(16,0x8005,0,True,0,0xbb3d),
    "openpgp24": CRC(24,0x864cfb,0xb704ce,False,0,0x21cf02),
    "iso32": CRC(32,0x04c11db7,0xffffffff,True,0xffffffff,0xcbf43926),
}


def program(spec, target=None):
    n = (spec.width+7)//8
    def split(value):
        return (value << (8*n-spec.width)).to_bytes(n,"big")

    lines = ["new: wait 0 0","wait 0 1"]
    # Preserve the last computed state until the next record starts.
    for i,value in enumerate(split(spec.initial)):
        lines.append(f"li r{i} {value}")
    lines += ["jump sample","more: wait 0 0","wait 0 1","sample: read r4 probe",
              "set 0 7","bit r0 7 flip","jump shift","flip: xori r4 2","shift:"]
    for i in range(n):
        lines.append(f"shl r{i}")
        if i+1<n:
            lines += [f"bit r{i+1} 7 carry{i}", f"jump ready{i}",
                      f"carry{i}: addi r{i} 1", f"ready{i}:"]
    lines += ["bit r4 1 reduce","jump done","reduce:"]
    for i,value in enumerate(split(spec.poly)):
        if value:
            lines.append(f"xori r{i} {value}")
    lines += ["done: bit r4 2 compare","jump more","compare: addi r6 1"]
    for i,value in enumerate(split(spec.raw(spec.check if target is None else target))):
        lines += [f"mov r5 r{i}",f"xori r5 {value}","jnz r5 bad"]
    lines += ["set 3 7","jump new","bad: addi r7 1","set 5 7","jump new"]
    text = "\n".join(lines)+"\n"
    assemble(text)
    return text


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("name",choices=PROFILES)
    cli.add_argument("--target",type=lambda x:int(x,0))
    cli.add_argument("--binary",type=Path)
    args = cli.parse_args()
    text = program(PROFILES[args.name],args.target)
    if args.binary:
        args.binary.write_bytes(image(text))
    print(text,end="")
