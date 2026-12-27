"""Convert a push-pull lane image to a framed update for field/load.rr."""
from pathlib import Path
import argparse
from struct import unpack

from host import packet
from rivet import assemble


def encode(source):
    program = assemble(source).packed()
    if program[0]:
        raise ValueError("external loader commits push-pull images only")
    stream = bytearray([0xd5])
    for word in unpack(">32H",program[1:]):
        stream.extend(packet(0x82,word)[1:])
    return bytes(stream)


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source",type=Path)
    cli.add_argument("destination",type=Path)
    args = cli.parse_args()
    args.destination.write_bytes(encode(args.source.read_text()))
